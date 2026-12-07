"""Carga de un mes (cliente + medio + periodo) en una sola transacción.

Flujo:
  1. Buscar el Excel del mes (aborta si hay dos para el mismo mes).
  2. SHA-256 del archivo: si ese contenido ya se cargó, se omite sin tocar la base.
  3. Leer, normalizar y validar filas (las malas se van a un CSV de rechazos).
  4. BEGIN TRANSACTION
       - registrar ARCHIVO
       - descartar filas cuya fila_origen ya está cargada para ese cliente/medio/mes
         (caso típico: el proveedor agrega filas al mismo Excel y lo vuelve a subir)
       - dar de alta dimensiones nuevas (reutiliza ids existentes)
       - resolver id_diccionario contra el catálogo del cliente
       - insertar hechos (y ratings en TV)
       - validar: filas y suma de inversión en la base == lo que se leyó del Excel
     COMMIT, o ROLLBACK si algo no cuadra. El error queda registrado en ARCHIVO.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

import pandas as pd
from sqlalchemy import delete, func, select, text, update
from sqlalchemy.engine import Connection, Engine

from etl import schema as s
from etl.config import ClienteConfig, Settings, carpeta_reporte
from etl.db import asegurar_periodo
from etl.descubrimiento import buscar_archivo, hash_archivo
from etl.diccionario import asegurar_diccionario
from etl.dimensiones import Novedades, asegurar, asegurar_dimensiones_medio, asegurar_jerarquia_producto, mapear
from etl.lectura import leer_excel
from etl.periodos import Periodo

log = logging.getLogger(__name__)

# Columnas de cada tabla de hechos que vienen del DataFrame (además de las comunes).
COLUMNAS_HECHOS = {
    "tv": ["id_canal", "id_programa", "id_tipo_spot", "id_version", "duracion_seg", "inserciones", "inversion"],
    "radio": ["id_estacion", "id_tipo_spot", "id_version", "campana", "cobertura", "inserciones",
              "duracion_seg", "duracion_total", "tarifa", "inversion"],
    "impreso": ["publicacion", "medio_impreso", "id_tipo_spot", "inversion"],
    "digital": ["canal", "sitio_web", "editor", "id_tipo_spot", "dispositivo", "pais", "campana",
                "version_texto", "impacto", "inserciones", "inversion", "valorizacion_usd"],
}
COMUNES = ["id_cliente", "id_periodo", "id_diccionario", "id_archivo", "fila_origen", "fecha"]


class ValidacionError(RuntimeError):
    """Lo insertado no cuadra con lo leído: se hace ROLLBACK del mes."""


@dataclass
class ResultadoCarga:
    cliente: str
    medio: str
    periodo: Periodo
    estado: str  # CARGADO | OMITIDO | SIN_ARCHIVO | ERROR  (en ARCHIVO también REEMPLAZADO)
    archivo: str | None = None
    id_archivo: int | None = None
    filas_leidas: int = 0
    filas_cargadas: int = 0
    filas_rechazadas: int = 0
    filas_duplicadas: int = 0
    filas_excluidas: int = 0
    inversion: float = 0.0
    novedades: dict[str, list[str]] = field(default_factory=dict)
    mensaje: str = ""


def _limpio(valor):
    """NaN/NaT -> None; numpy -> tipos nativos (los drivers no aceptan numpy)."""
    if valor is None:
        return None
    if isinstance(valor, float) and pd.isna(valor):
        return None
    if hasattr(valor, "item"):
        return valor.item()
    return valor


def _registros(df: pd.DataFrame, columnas: list[str]) -> list[dict]:
    presentes = [c for c in columnas if c in df]
    return [{k: _limpio(v) for k, v in r.items()} for r in df[presentes].to_dict("records")]


def _filas_ya_cargadas(conn: Connection, tabla, id_cliente: int, id_periodo: int, id_medio: int) -> set[int]:
    q = (
        select(tabla.c.fila_origen)
        .join(s.archivo, s.archivo.c.id_archivo == tabla.c.id_archivo)
        .where(s.archivo.c.id_cliente == id_cliente,
               s.archivo.c.id_periodo == id_periodo,
               s.archivo.c.id_medio == id_medio,
               s.archivo.c.estado == "CARGADO")
    )
    return {r[0] for r in conn.execute(q)}


def _hash_ya_cargado(conn: Connection, id_cliente: int, h: str) -> int | None:
    r = conn.execute(select(s.archivo.c.id_archivo).where(
        s.archivo.c.id_cliente == id_cliente, s.archivo.c.hash_archivo == h,
        s.archivo.c.estado == "CARGADO")).first()
    return r[0] if r else None


def _excluidas(conn: Connection, id_cliente: int, ids_diccionario: list[int]) -> set[int]:
    """Ids de diccionario que NO son visibles para el cliente (excluidos o sin catalogar)."""
    if not ids_diccionario:
        return set()
    q = text("SELECT id_diccionario FROM vw_diccionario_visible WHERE id_cliente = :c AND es_visible = 0")
    no_visibles = {r[0] for r in conn.execute(q, {"c": id_cliente})}
    return no_visibles & set(ids_diccionario)


def _guardar_rechazos(settings: Settings, cliente: ClienteConfig, medio: str, periodo: Periodo,
                      rechazadas: pd.DataFrame) -> Path | None:
    if rechazadas.empty:
        return None
    carpeta = carpeta_reporte(settings, cliente.codigo, "rechazadas")
    ruta = carpeta / f"{medio}_{periodo.id}_{datetime.now():%Y%m%d_%H%M%S}.csv"
    rechazadas.to_csv(ruta, index=False, encoding="utf-8-sig")
    return ruta


def _insertar_ratings(conn: Connection, ratings: pd.DataFrame, id_archivo: int, novedades: Novedades) -> int:
    if ratings is None or ratings.empty:
        return 0
    ids_target = asegurar(conn, s.tv_target, ["target"], ratings, novedades)
    ratings = ratings.assign(id_target=mapear(ratings, ["target"], ids_target))
    spots = dict(conn.execute(
        select(s.tv_spot.c.fila_origen, s.tv_spot.c.id_tv_spot).where(s.tv_spot.c.id_archivo == id_archivo)).all())
    ratings = ratings[ratings["fila_origen"].isin(spots)]
    ratings = ratings.assign(id_tv_spot=ratings["fila_origen"].map(spots), id_archivo=id_archivo)
    registros = _registros(ratings, ["id_tv_spot", "id_target", "id_archivo", "rating_pct", "rating_miles"])
    if registros:
        conn.execute(s.tv_rating.insert(), registros)
    return len(registros)


def _borrar_mes(conn: Connection, tabla, id_cliente: int, id_periodo: int, id_medio: int) -> int:
    """--reemplazar: borra lo cargado de ese cliente/medio/mes y marca sus ARCHIVO como REEMPLAZADO."""
    ids = [r[0] for r in conn.execute(select(s.archivo.c.id_archivo).where(
        s.archivo.c.id_cliente == id_cliente, s.archivo.c.id_periodo == id_periodo,
        s.archivo.c.id_medio == id_medio, s.archivo.c.estado == "CARGADO"))]
    if not ids:
        return 0
    if tabla is s.tv_spot:
        conn.execute(delete(s.tv_rating).where(s.tv_rating.c.id_archivo.in_(ids)))
    borradas = conn.execute(delete(tabla).where(tabla.c.id_archivo.in_(ids))).rowcount
    conn.execute(update(s.archivo).where(s.archivo.c.id_archivo.in_(ids)).values(estado="REEMPLAZADO"))
    return borradas


def _validar(conn: Connection, tabla, id_archivo: int, esperado_filas: int, esperado_inversion: float,
             tolerancia: float) -> None:
    filas, inversion = conn.execute(
        select(func.count(), func.coalesce(func.sum(tabla.c.inversion), 0)).where(tabla.c.id_archivo == id_archivo)
    ).one()
    if filas != esperado_filas:
        raise ValidacionError(f"filas en base ({filas}) != filas válidas del Excel ({esperado_filas})")
    if abs(float(inversion) - esperado_inversion) > tolerancia:
        raise ValidacionError(
            f"inversión en base ({float(inversion):,.2f}) != inversión del Excel ({esperado_inversion:,.2f})")


def cargar_mes(engine: Engine, settings: Settings, cliente: ClienteConfig, medio: str,
               periodo: Periodo, reemplazar: bool = False) -> ResultadoCarga:
    res = ResultadoCarga(cliente.codigo, medio, periodo, estado="SIN_ARCHIVO")
    cfg_medio = settings.medios[medio]
    ruta = buscar_archivo(settings.carpeta_entrada, cliente.codigo, medio, periodo)  # puede abortar
    if ruta is None:
        res.mensaje = "no hay archivo para este mes"
        return res
    res.archivo = ruta.name
    h = hash_archivo(ruta)

    with engine.connect() as conn:
        previo = _hash_ya_cargado(conn, cliente.id_cliente, h)
    if previo and not reemplazar:
        res.estado, res.id_archivo = "OMITIDO", previo
        res.mensaje = f"mismo contenido ya cargado (ARCHIVO {previo})"
        return res

    tabla = s.TABLA_HECHOS[medio]
    datos_archivo = {
        "id_cliente": cliente.id_cliente, "id_periodo": periodo.id, "id_medio": cfg_medio.id_medio,
        "nombre_archivo": ruta.name, "ruta_relativa": str(ruta.relative_to(settings.carpeta_entrada)),
        "hash_archivo": h,
    }
    try:
        lectura = leer_excel(ruta, cfg_medio, settings, periodo)
        res.filas_leidas = lectura.filas_leidas
        res.filas_rechazadas = len(lectura.rechazadas)
        ruta_rechazos = _guardar_rechazos(settings, cliente, medio, periodo, lectura.rechazadas)

        with engine.begin() as conn:  # ---- una transacción por mes
            asegurar_periodo(conn, periodo)
            id_archivo = conn.execute(s.archivo.insert().values(
                **datos_archivo, filas_archivo=lectura.filas_archivo, filas_leidas=lectura.filas_leidas,
                estado="CARGANDO")).inserted_primary_key[0]

            if reemplazar:
                borradas = _borrar_mes(conn, tabla, cliente.id_cliente, periodo.id, cfg_medio.id_medio)
                res.mensaje = f"reemplazó {borradas} filas anteriores"
            ya = _filas_ya_cargadas(conn, tabla, cliente.id_cliente, periodo.id, cfg_medio.id_medio)
            df = lectura.validas[~lectura.validas["fila_origen"].isin(ya)].copy()
            res.filas_duplicadas = len(lectura.validas) - len(df)

            novedades = Novedades()
            if not df.empty:
                df = asegurar_jerarquia_producto(conn, df, novedades)
                df = asegurar_diccionario(conn, cliente, df, novedades)
                df = asegurar_dimensiones_medio(conn, medio, df, novedades)
                if medio == "radio" and {"inserciones", "duracion_seg"} <= set(df):
                    df["duracion_total"] = df["inserciones"] * df["duracion_seg"]
                df = df.assign(id_periodo=periodo.id, id_archivo=id_archivo)
                conn.execute(tabla.insert(), _registros(df, COMUNES + COLUMNAS_HECHOS[medio]))
                if medio == "tv":
                    _insertar_ratings(conn, lectura.ratings, id_archivo, novedades)

            esperado = float(df["inversion"].sum()) if not df.empty else 0.0
            _validar(conn, tabla, id_archivo, len(df), esperado, settings.tolerancia_inversion)
            if res.filas_leidas != len(df) + res.filas_duplicadas + res.filas_rechazadas:
                raise ValidacionError("leídas != cargadas + duplicadas + rechazadas")

            excluidos = _excluidas(conn, cliente.id_cliente, df["id_diccionario"].dropna().unique().tolist() if not df.empty else [])
            res.filas_excluidas = int(df["id_diccionario"].isin(excluidos).sum()) if not df.empty else 0
            res.filas_cargadas, res.inversion = len(df), esperado

            conn.execute(update(s.archivo).where(s.archivo.c.id_archivo == id_archivo).values(
                filas_cargadas=res.filas_cargadas, filas_rechazadas=res.filas_rechazadas,
                filas_duplicadas=res.filas_duplicadas, filas_excluidas=res.filas_excluidas,
                estado="CARGADO",
                mensaje_error=f"rechazos en {ruta_rechazos.name}" if ruta_rechazos else None))
        # COMMIT hecho: ahora sí las novedades son reales
        res.estado, res.id_archivo = "CARGADO", id_archivo
        res.novedades = {k: v for k, v in novedades.por_tabla.items() if v}
        return res

    except Exception as exc:  # noqa: BLE001 - cualquier error del mes => ROLLBACK + registro
        log.exception("Falló la carga de %s/%s/%s", cliente.codigo, medio, periodo)
        res.estado, res.mensaje = "ERROR", f"{type(exc).__name__}: {exc}"
        try:
            with engine.begin() as conn:
                asegurar_periodo(conn, periodo)
                conn.execute(s.archivo.insert().values(
                    **datos_archivo, estado="ERROR", filas_leidas=res.filas_leidas,
                    filas_rechazadas=res.filas_rechazadas, mensaje_error=res.mensaje[:2000]))
        except Exception:  # noqa: BLE001 - no tapar el error original
            log.exception("Tampoco se pudo registrar el error en ARCHIVO")
        return res
