"""Verificación del Excel contra la base. SOLO LECTURA: nunca escribe en la base.

Tres comparaciones, de la más barata a la más cara:

    1. conteos      filas válidas del Excel vs filas en la tabla de hechos
    2. totales      suma de inversión
    3. fila por fila  la "huella" de cada registro (fecha, producto, vehículo, inversión),
                      comparada por cuántas veces aparece

La 3 es la que importa. Estos datos no traen una llave única por fila (dos spots idénticos el
mismo día pueden ser legítimos), así que no se compara por llave sino como multiconjunto:
si el Excel trae una huella 3 veces y la base 2, falta una.

Nota de TV: la inversión se suma sobre TV_SPOT, nunca sobre TV_RATING (ahí cada spot se repite
una vez por target y el total saldría multiplicado).

`historico` aplica lo mismo a todos los meses y deja una tabla de control en CSV y Markdown.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path

import pandas as pd
from sqlalchemy import select
from sqlalchemy.engine import Engine

from etl import schema as s
from etl.config import ClienteConfig, Settings, carpeta_reporte
from etl.descubrimiento import MesDuplicadoError, buscar_archivo, periodos_disponibles
from etl.lectura import FormatoArchivoError, leer_excel
from etl.periodos import Periodo

CAMPOS_HUELLA = ["fecha", "categoria", "marca", "submarca", "producto", "vehiculo", "inversion"]
VEHICULO_EXCEL = {"tv": "canal", "radio": "estacion", "impreso": "publicacion", "digital": "canal"}


@dataclass
class ResultadoVerificacion:
    cliente: str
    medio: str
    periodo: str
    estado: str
    filas_excel: int = 0
    filas_base: int = 0
    inversion_excel: float = 0.0
    inversion_base: float = 0.0
    faltan: int = 0
    sobran: int = 0
    detalle: str = ""


def _huella(fila) -> tuple:
    *texto, inversion = fila
    return (*(str(v) for v in texto), round(float(inversion), 2))


def _consulta_base(medio: str):
    f = s.TABLA_HECHOS[medio]
    d, cat, m, sm, p = s.diccionario, s.categoria, s.marca, s.submarca, s.producto
    if medio == "tv":
        vehiculo, extra = s.tv_canal.c.canal, (s.tv_canal, s.tv_canal.c.id_canal == f.c.id_canal)
    elif medio == "radio":
        vehiculo, extra = s.radio_estacion.c.estacion, (s.radio_estacion, s.radio_estacion.c.id_estacion == f.c.id_estacion)
    else:
        vehiculo, extra = (f.c.publicacion if medio == "impreso" else f.c.canal), None
    q = (select(f.c.fecha, cat.c.categoria, m.c.marca, sm.c.submarca, p.c.producto, vehiculo, f.c.inversion)
         .join(d, d.c.id_diccionario == f.c.id_diccionario)
         .join(cat, cat.c.id_categoria == d.c.id_categoria)
         .join(m, m.c.id_marca == d.c.id_marca)
         .join(sm, sm.c.id_submarca == d.c.id_submarca)
         .join(p, p.c.id_producto == d.c.id_producto))
    if extra is not None:
        q = q.join(*extra)
    return q, f


def huellas_base(engine: Engine, id_cliente: int, medio: str, periodo: Periodo) -> Counter:
    q, f = _consulta_base(medio)
    q = q.where(f.c.id_cliente == id_cliente, f.c.id_periodo == periodo.id)
    with engine.connect() as conn:
        return Counter(_huella(r) for r in conn.execute(q))


def huellas_excel(validas: pd.DataFrame, medio: str) -> Counter:
    df = validas.rename(columns={VEHICULO_EXCEL[medio]: "vehiculo"})
    return Counter(_huella(r) for r in df[CAMPOS_HUELLA].itertuples(index=False))


def periodos_en_base(engine: Engine, id_cliente: int, medio: str) -> list[Periodo]:
    f = s.TABLA_HECHOS[medio]
    with engine.connect() as conn:
        ids = conn.execute(select(f.c.id_periodo).where(f.c.id_cliente == id_cliente).distinct()).scalars()
        return sorted(Periodo(i // 100, i % 100) for i in ids)


def _suma(c: Counter) -> float:
    return round(sum(h[-1] * n for h, n in c.items()), 2)


def verificar_mes(engine: Engine, settings: Settings, cliente: ClienteConfig, medio: str,
                  periodo: Periodo, guardar_detalle: bool = True) -> ResultadoVerificacion:
    res = ResultadoVerificacion(cliente.codigo, medio, str(periodo), estado="")
    base = huellas_base(engine, cliente.id_cliente, medio, periodo)
    res.filas_base, res.inversion_base = sum(base.values()), _suma(base)

    try:
        ruta = buscar_archivo(settings.carpeta_entrada, cliente.codigo, medio, periodo)
        if ruta is None:
            res.estado = "sin Excel" if base else "vacío"
            return res
        lect = leer_excel(ruta, settings.medios[medio], settings, periodo)
    except (MesDuplicadoError, FormatoArchivoError) as exc:
        res.estado, res.detalle = "error Excel", str(exc)
        return res

    excel = huellas_excel(lect.validas, medio)
    res.filas_excel, res.inversion_excel = sum(excel.values()), _suma(excel)
    faltan, sobran = excel - base, base - excel
    res.faltan, res.sobran = sum(faltan.values()), sum(sobran.values())

    if not base:
        res.estado = "sin cargar"
    elif not faltan and not sobran:
        res.estado = "cuadra"
    elif faltan and not sobran:
        res.estado = "incompleto"
    elif sobran and not faltan:
        res.estado = "de más"
    else:
        res.estado = "NO cuadra"

    if guardar_detalle and res.estado in {"incompleto", "de más", "NO cuadra"}:
        filas = ([{"lado": "falta en base", "veces": n, **dict(zip(CAMPOS_HUELLA, h))} for h, n in faltan.items()]
                 + [{"lado": "sobra en base", "veces": n, **dict(zip(CAMPOS_HUELLA, h))} for h, n in sobran.items()])
        ruta_csv = carpeta_reporte(settings, cliente.codigo, "verificacion") / \
            f"dif_{medio}_{periodo.id}_{datetime.now():%Y%m%d_%H%M%S}.csv"
        pd.DataFrame(filas[:1000]).to_csv(ruta_csv, index=False, encoding="utf-8-sig")
        res.detalle = str(ruta_csv)
    return res


def historico(engine: Engine, settings: Settings, cliente: ClienteConfig,
              medios: list[str]) -> tuple[list[ResultadoVerificacion], Path, Path]:
    """Verifica todos los meses (los que tienen Excel y los que están en la base) y guarda la tabla."""
    resultados = []
    for medio in medios:
        periodos = sorted(set(periodos_disponibles(settings.carpeta_entrada, cliente.codigo, medio))
                          | set(periodos_en_base(engine, cliente.id_cliente, medio)))
        resultados += [verificar_mes(engine, settings, cliente, medio, p, guardar_detalle=False) for p in periodos]

    carpeta = carpeta_reporte(settings, cliente.codigo, "historico")
    sello = f"{datetime.now():%Y%m%d_%H%M%S}"
    df = pd.DataFrame([asdict(r) for r in resultados]).drop(columns=["cliente"], errors="ignore")
    ruta_csv, ruta_md = carpeta / f"historico_{sello}.csv", carpeta / f"historico_{sello}.md"
    df.to_csv(ruta_csv, index=False, encoding="utf-8-sig")
    ruta_md.write_text(_markdown(cliente, df), encoding="utf-8")
    return resultados, ruta_csv, ruta_md


def _markdown(cliente: ClienteConfig, df: pd.DataFrame) -> str:
    lineas = [f"# Histórico de carga: {cliente.nombre}", "",
              f"Generado {datetime.now():%Y-%m-%d %H:%M}.", ""]
    if df.empty:
        return "\n".join(lineas + ["Sin periodos.", ""])
    lineas += ["| medio | periodo | Excel | base | faltan | sobran | inversión Excel | inversión base | estado |",
               "|---|---|--:|--:|--:|--:|--:|--:|---|"]
    for r in df.itertuples(index=False):
        lineas.append(f"| {r.medio} | {r.periodo} | {r.filas_excel:,} | {r.filas_base:,} | {r.faltan:,} | "
                      f"{r.sobran:,} | {r.inversion_excel:,.2f} | {r.inversion_base:,.2f} | {r.estado} |")
    conteo = df["estado"].value_counts()
    lineas += ["", "**Resumen:** " + " · ".join(f"{estado}: {n}" for estado, n in conteo.items()), ""]
    return "\n".join(lineas)
