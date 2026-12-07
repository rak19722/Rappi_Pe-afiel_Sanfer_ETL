"""Análisis previo de los Excel. NO toca la base.

Antes de cargar un mes conviene ver qué trae: si cambiaron los encabezados, cuántas filas
se van a rechazar y por qué, si hay filas repetidas y qué marcas/categorías aparecen.
El resultado es un Excel con una hoja por tema:

    resumen          por archivo: filas, válidas, rechazadas, repetidas, inversión
    encabezados      columnas reconocidas, desconocidas y requeridas que faltan
    inconsistencias  fila por fila: qué está mal (fecha de otro mes, vacíos, números que no son números)
    repetidas        filas idénticas dentro del mismo archivo (pueden ser legítimas: revisar)
    marcas           marca + compañía, en cuántos periodos aparece, filas e inversión
    categorias       categoría + sector
    submarcas        marca + submarca
    productos        marca + submarca + producto
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import pandas as pd

from etl.config import ClienteConfig, Settings, carpeta_reporte
from etl.descubrimiento import MesDuplicadoError, buscar_archivo
from etl.lectura import FormatoArchivoError, leer_excel
from etl.periodos import Periodo


@dataclass
class ResultadoAnalisis:
    cliente: str
    medio: str
    archivos: int
    filas_validas: int
    filas_rechazadas: int
    filas_repetidas: int
    reporte: Path | None


def _encabezados(ruta: Path, settings: Settings, medio: str) -> dict:
    cfg = settings.medios[medio]
    columnas = [str(c).strip() for c in pd.read_excel(ruta, nrows=0).columns]
    conocidas = {k.lower(): v for k, v in {**settings.columnas_producto, **cfg.columnas}.items()}
    prefijos = tuple(p.lower() for p in cfg.prefijos_rating)
    reconocidas = [c for c in columnas if c.lower() in conocidas or c.lower().startswith(prefijos or ("\0",))]
    desconocidas = [c for c in columnas if c not in reconocidas]
    presentes = {conocidas[c.lower()] for c in columnas if c.lower() in conocidas}
    faltan = sorted(set(cfg.requeridas + ["categoria", "marca"]) - presentes)
    return {"archivo": ruta.name, "columnas": len(columnas), "reconocidas": ", ".join(reconocidas),
            "desconocidas": ", ".join(desconocidas), "requeridas_faltantes": ", ".join(faltan)}


def _catalogo(validas: pd.DataFrame, llaves: list[str]) -> pd.DataFrame:
    if validas.empty:
        return pd.DataFrame(columns=[*llaves, "periodos", "filas", "inversion"])
    return (validas.groupby(llaves, dropna=False)
            .agg(periodos=("periodo", "nunique"), filas=("fila_origen", "size"), inversion=("inversion", "sum"))
            .reset_index().sort_values("inversion", ascending=False))


def analizar(settings: Settings, cliente: ClienteConfig, medio: str,
             periodos: list[Periodo]) -> ResultadoAnalisis:
    resumen, encabezados, inconsistencias, repetidas, todas = [], [], [], [], []

    for periodo in periodos:
        try:
            ruta = buscar_archivo(settings.carpeta_entrada, cliente.codigo, medio, periodo)
        except MesDuplicadoError as exc:
            resumen.append({"periodo": str(periodo), "archivo": "", "estado": f"ERROR: {exc}"})
            continue
        if ruta is None:
            continue
        encabezados.append({"periodo": str(periodo), **_encabezados(ruta, settings, medio)})
        try:
            lect = leer_excel(ruta, settings.medios[medio], settings, periodo)
        except FormatoArchivoError as exc:
            resumen.append({"periodo": str(periodo), "archivo": ruta.name, "estado": f"ERROR: {exc}"})
            continue

        validas = lect.validas.assign(periodo=str(periodo), archivo=ruta.name)
        columnas_datos = [c for c in lect.validas.columns if c != "fila_origen"]
        dup = validas[validas.duplicated(subset=columnas_datos, keep=False)]
        repetidas.append(dup)
        todas.append(validas)
        if not lect.rechazadas.empty:
            r = lect.rechazadas
            inconsistencias.append(pd.DataFrame({
                "periodo": str(periodo), "archivo": ruta.name, "fila_origen": r["fila_origen"],
                "motivo": r["motivo"], "valor_fecha": r.get("Date"), "valor_marca": r.get("Marca"),
                "valor_inversion": r.get("Inversion"),
            }))
        resumen.append({
            "periodo": str(periodo), "archivo": ruta.name, "estado": "ok",
            "filas_archivo": lect.filas_archivo, "filas_leidas": lect.filas_leidas,
            "validas": len(lect.validas), "rechazadas": len(lect.rechazadas),
            "repetidas_en_archivo": len(dup),
            "inversion": float(lect.validas["inversion"].sum()),
            "inserciones": float(lect.validas["inserciones"].sum()) if "inserciones" in lect.validas else None,
        })

    if not resumen:
        return ResultadoAnalisis(cliente.codigo, medio, 0, 0, 0, 0, None)

    validas = pd.concat(todas) if todas else pd.DataFrame(columns=["periodo", "fila_origen", "inversion"])
    hojas = {
        "resumen": pd.DataFrame(resumen),
        "encabezados": pd.DataFrame(encabezados),
        "inconsistencias": pd.concat(inconsistencias) if inconsistencias else pd.DataFrame(),
        "repetidas": pd.concat(repetidas) if repetidas else pd.DataFrame(),
        "marcas": _catalogo(validas, ["marca", "compania"] if "compania" in validas else ["marca"]),
        "categorias": _catalogo(validas, ["categoria", "sector"] if "sector" in validas else ["categoria"]),
        "submarcas": _catalogo(validas, ["marca", "submarca"]),
        "productos": _catalogo(validas, ["marca", "submarca", "producto"]),
    }
    etiqueta = str(periodos[0].id) if len(periodos) == 1 else f"{periodos[0].id}-{periodos[-1].id}"
    ruta_reporte = carpeta_reporte(settings, cliente.codigo, "analisis") / \
        f"analisis_{medio}_{etiqueta}_{datetime.now():%Y%m%d_%H%M%S}.xlsx"
    with pd.ExcelWriter(ruta_reporte, engine="openpyxl") as xls:
        for nombre, df in hojas.items():
            df.to_excel(xls, sheet_name=nombre, index=False)

    r = pd.DataFrame(resumen)
    suma = (lambda c: int(r[c].sum()) if c in r else 0)
    return ResultadoAnalisis(cliente.codigo, medio, int((r["estado"] == "ok").sum()),
                             suma("validas"), suma("rechazadas"), suma("repetidas_en_archivo"), ruta_reporte)
