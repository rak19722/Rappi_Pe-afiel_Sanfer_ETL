"""Localiza el Excel de cada cliente/medio/mes en la carpeta de entrada.

Estructura esperada (la misma que tenía la carpeta sincronizada de SharePoint):

    data/entrada/<codigo_cliente>/<medio>/<YYYY>/<MM>_<lo-que-sea>.xlsx
    data/entrada/bebidas_aurora/tv/2026/08_tv_agosto.xlsx

El prefijo MM_ es lo que amarra el archivo a un mes. Si hay dos archivos con el mismo
prefijo no hay forma segura de saber cuál es el bueno, así que se aborta.
"""
from __future__ import annotations

import hashlib
from pathlib import Path

from etl.periodos import Periodo

EXTENSIONES = {".xlsx", ".xlsm", ".xls"}


class MesDuplicadoError(RuntimeError):
    """Dos o más Excel dicen ser del mismo mes."""


def carpeta_medio(entrada: Path, codigo_cliente: str, medio: str, year: int) -> Path:
    return entrada / codigo_cliente / medio / str(year)


def buscar_archivo(entrada: Path, codigo_cliente: str, medio: str, periodo: Periodo) -> Path | None:
    carpeta = carpeta_medio(entrada, codigo_cliente, medio, periodo.year)
    if not carpeta.is_dir():
        return None
    candidatos = sorted(
        p for p in carpeta.iterdir()
        if p.is_file()
        and p.suffix.lower() in EXTENSIONES
        and p.name.startswith(periodo.prefijo)
        and not p.name.startswith("~$")  # archivos temporales de Excel abierto
    )
    if len(candidatos) > 1:
        nombres = ", ".join(p.name for p in candidatos)
        raise MesDuplicadoError(
            f"{codigo_cliente}/{medio}: hay {len(candidatos)} archivos para {periodo} ({nombres}). "
            "Deja solo uno y vuelve a correr."
        )
    return candidatos[0] if candidatos else None


def hash_archivo(ruta: Path, bloque: int = 1 << 20) -> str:
    """SHA-256 del contenido: identidad del archivo sin importar su nombre."""
    h = hashlib.sha256()
    with ruta.open("rb") as fh:
        for trozo in iter(lambda: fh.read(bloque), b""):
            h.update(trozo)
    return h.hexdigest()


def periodos_disponibles(entrada: Path, codigo_cliente: str, medio: str) -> list[Periodo]:
    """Periodos que tienen al menos un Excel en la carpeta (por año y prefijo MM_)."""
    base = entrada / codigo_cliente / medio
    encontrados = set()
    if not base.is_dir():
        return []
    for carpeta_year in base.iterdir():
        if not (carpeta_year.is_dir() and carpeta_year.name.isdigit()):
            continue
        for p in carpeta_year.iterdir():
            prefijo = p.name[:3]
            if (p.suffix.lower() in EXTENSIONES and not p.name.startswith("~$")
                    and prefijo[:2].isdigit() and prefijo[2] == "_" and 1 <= int(prefijo[:2]) <= 12):
                encontrados.add(Periodo(int(carpeta_year.name), int(prefijo[:2])))
    return sorted(encontrados)
