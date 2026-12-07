"""Lectura y validación de un Excel mensual.

Devuelve dos DataFrames: filas válidas (ya normalizadas) y filas rechazadas con su motivo.
Una fila se rechaza si:
  * le falta un campo requerido (fecha, categoría, marca, vehículo, inversión),
  * la fecha no se puede interpretar (filas de totales, encabezados repetidos, notas),
  * la fecha no cae en el mes del archivo (evita mezclar meses),
  * la inversión no es numérica o es negativa.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from etl.config import MedioConfig, Settings
from etl.normalize import normalizar_serie
from etl.periodos import Periodo

CAMPOS_PRODUCTO_REQUERIDOS = ["categoria", "marca"]
CAMPOS_NUMERICOS = ["inversion", "inserciones", "duracion_seg", "tarifa", "impacto", "valorizacion_usd"]
# Campos de texto libre que se normalizan (los de producto y dimensiones).
CAMPOS_TEXTO = ["categoria", "sector", "subsector", "marca", "compania", "submarca", "producto",
                "canal", "programa", "tipo_spot", "version", "estacion", "localidad", "publicacion",
                "medio_impreso", "sitio_web", "editor", "dispositivo", "pais", "cobertura"]


class FormatoArchivoError(ValueError):
    """El Excel no tiene las columnas mínimas: se rechaza el archivo completo."""


@dataclass
class Lectura:
    validas: pd.DataFrame
    rechazadas: pd.DataFrame
    ratings: pd.DataFrame  # solo TV: fila_origen, target, rating_pct, rating_miles
    filas_archivo: int
    filas_leidas: int


def _mapa_encabezados(columnas, mapeo: dict[str, str]) -> dict[str, str]:
    """Empata encabezados sin importar mayúsculas ni espacios extra."""
    clave = {k.strip().lower(): v for k, v in mapeo.items()}
    return {c: clave[str(c).strip().lower()] for c in columnas if str(c).strip().lower() in clave}


def _ratings_tv(df: pd.DataFrame, prefijos: dict[str, str]) -> pd.DataFrame:
    """Columnas anchas 'Rtg% HOGARES', 'Rtg (000) HOGARES' -> filas (fila_origen, target, ...)."""
    partes = []
    for prefijo, campo in prefijos.items():
        for col in df.columns:
            if isinstance(col, str) and col.startswith(prefijo):
                target = col[len(prefijo):].strip().upper()
                partes.append(pd.DataFrame({
                    "fila_origen": df["fila_origen"],
                    "target": target,
                    "campo": campo,
                    "valor": pd.to_numeric(df[col], errors="coerce"),
                }))
    if not partes:
        return pd.DataFrame(columns=["fila_origen", "target", "rating_pct", "rating_miles"])
    largo = pd.concat(partes).dropna(subset=["valor"])
    ancho = largo.pivot_table(index=["fila_origen", "target"], columns="campo", values="valor",
                              aggfunc="first").reset_index()
    for campo in ("rating_pct", "rating_miles"):
        if campo not in ancho:
            ancho[campo] = None
    return ancho[["fila_origen", "target", "rating_pct", "rating_miles"]]


def leer_excel(ruta: Path, medio: MedioConfig, settings: Settings, periodo: Periodo) -> Lectura:
    crudo = pd.read_excel(ruta, sheet_name=0, dtype=object, engine="openpyxl")
    filas_archivo = len(crudo)
    crudo["fila_origen"] = crudo.index + 2  # +1 encabezado, +1 porque Excel cuenta desde 1
    crudo = crudo.dropna(how="all", subset=[c for c in crudo.columns if c != "fila_origen"])
    filas_leidas = len(crudo)

    mapeo = {**settings.columnas_producto, **medio.columnas}
    renombres = _mapa_encabezados(crudo.columns, mapeo)
    faltantes = set(medio.requeridas + CAMPOS_PRODUCTO_REQUERIDOS) - set(renombres.values())
    if faltantes:
        raise FormatoArchivoError(f"{ruta.name}: faltan columnas {sorted(faltantes)}")

    ratings = _ratings_tv(crudo, medio.prefijos_rating) if medio.prefijos_rating else None
    df = crudo.rename(columns=renombres)[list(renombres.values()) + ["fila_origen"]].copy()

    for campo in CAMPOS_TEXTO:
        if campo in df:
            df[campo] = normalizar_serie(df[campo])
    for campo in CAMPOS_NUMERICOS:
        if campo in df:
            df[campo] = pd.to_numeric(df[campo], errors="coerce")
    df["fecha"] = pd.to_datetime(df["fecha"], errors="coerce", dayfirst=True).dt.date

    # Jerarquía incompleta: submarca vacía hereda la marca; producto vacío hereda la submarca.
    df["submarca"] = df.get("submarca", pd.Series(index=df.index, dtype=object)).fillna(df["marca"])
    df["producto"] = df.get("producto", pd.Series(index=df.index, dtype=object)).fillna(df["submarca"])

    motivo = pd.Series(None, index=df.index, dtype=object)

    def marcar(mascara, texto):
        motivo.loc[mascara & motivo.isna()] = texto

    for campo in sorted(set(medio.requeridas + CAMPOS_PRODUCTO_REQUERIDOS) - {"fecha", "inversion"}):
        marcar(df[campo].isna(), f"falta {campo}")
    marcar(df["fecha"].isna(), "fecha inválida")
    fuera = df["fecha"].notna() & ~df["fecha"].between(periodo.inicio, periodo.fin)
    marcar(fuera, f"fecha fuera de {periodo}")
    marcar(df["inversion"].isna(), "inversión no numérica")
    marcar(df["inversion"] < 0, "inversión negativa")
    for campo in ("inserciones", "duracion_seg", "impacto"):
        if campo in df:
            marcar(df[campo] < 0, f"{campo} negativo")

    rechazadas = crudo.loc[motivo.notna()].copy()
    rechazadas.insert(0, "fila_origen", rechazadas.pop("fila_origen"))
    rechazadas.insert(1, "motivo", motivo[motivo.notna()])
    validas = df.loc[motivo.isna()].copy()
    if "inserciones" in validas:
        validas["inserciones"] = validas["inserciones"].fillna(1)

    if ratings is not None:
        ratings = ratings[ratings["fila_origen"].isin(validas["fila_origen"])]
    return Lectura(validas, rechazadas, ratings, filas_archivo, filas_leidas)
