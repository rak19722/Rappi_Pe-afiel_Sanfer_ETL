"""Alta de dimensiones con reutilización de ids.

Regla: si la marca (o canal, programa, etc.) ya existe, se usa su id; solo se insertan
las que faltan y se reportan como nuevas para que el analista las revise.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field

import pandas as pd
from sqlalchemy import Table, select
from sqlalchemy.engine import Connection

from etl import schema as s


@dataclass
class Novedades:
    """Valores nuevos dados de alta en una carga, por tabla."""
    por_tabla: dict[str, list[str]] = field(default_factory=lambda: defaultdict(list))

    def agregar(self, tabla: str, valores) -> None:
        self.por_tabla[tabla].extend(" / ".join(map(str, v)) if isinstance(v, tuple) else str(v)
                                     for v in valores)

    def resumen(self) -> dict[str, int]:
        return {t: len(v) for t, v in self.por_tabla.items() if v}


def _pk(tabla: Table):
    return list(tabla.primary_key.columns)[0]


def asegurar(conn: Connection, tabla: Table, llaves: list[str], filas: pd.DataFrame,
             novedades: Novedades, extras: list[str] | None = None) -> dict[tuple, int]:
    """Devuelve {tupla_llave: id} para todas las combinaciones de `filas[llaves]`.

    Inserta las que no existen (con columnas `extras`, p. ej. compania de una marca).
    """
    extras = [c for c in (extras or []) if c in filas]
    unicos = filas[llaves + extras].dropna(subset=llaves).drop_duplicates(subset=llaves)
    if unicos.empty:
        return {}
    buscadas = [tuple(r) for r in unicos[llaves].itertuples(index=False)]
    cols = [tabla.c[c] for c in llaves]
    pk = _pk(tabla)

    def consultar(valores):
        # Se filtra por la primera columna (SQL Server no soporta "(a, b) IN (...)") y el resto
        # de la llave se compara en Python. Lotes de 2000 por el límite de 2100 parámetros.
        objetivo = set(valores)
        primeras = sorted({v[0] for v in valores}, key=str)
        existentes = {}
        for i in range(0, len(primeras), 2000):
            filtro = cols[0].in_(primeras[i:i + 2000])
            for fila in conn.execute(select(pk, *cols).where(filtro)):
                llave = tuple(fila[1:])
                if llave in objetivo:
                    existentes[llave] = fila[0]
        return existentes

    ids = consultar(buscadas)
    faltantes = unicos[[t not in ids for t in buscadas]]
    if not faltantes.empty:
        registros = [
            {k: (None if pd.isna(v) else v) for k, v in r.items()}
            for r in faltantes.to_dict("records")
        ]
        conn.execute(tabla.insert(), registros)
        nuevas = [tuple(r) for r in faltantes[llaves].itertuples(index=False)]
        ids.update(consultar(nuevas))
        # Se reporta solo la parte legible de la llave (sin ids de la tabla padre).
        legibles = [i for i, k in enumerate(llaves) if not k.startswith("id_")] or [len(llaves) - 1]
        novedades.agregar(tabla.name, [tuple(n[i] for i in legibles) if len(legibles) > 1 else n[legibles[0]]
                                       for n in nuevas])
    return ids


def mapear(df: pd.DataFrame, llaves: list[str], ids: dict[tuple, int]) -> pd.Series:
    """Columna de ids para cada fila de df según sus llaves (None si la llave es nula)."""
    return pd.Series(
        [ids.get(tuple(r)) for r in df[llaves].itertuples(index=False)],
        index=df.index, dtype=object,
    )


def asegurar_jerarquia_producto(conn: Connection, df: pd.DataFrame, novedades: Novedades) -> pd.DataFrame:
    """Agrega a df las columnas id_categoria, id_marca, id_submarca, id_producto."""
    df = df.copy()
    ids = asegurar(conn, s.categoria, ["categoria"], df, novedades, extras=["sector", "subsector"])
    df["id_categoria"] = mapear(df, ["categoria"], ids)

    ids = asegurar(conn, s.marca, ["marca"], df, novedades, extras=["compania"])
    df["id_marca"] = mapear(df, ["marca"], ids)

    ids = asegurar(conn, s.submarca, ["id_marca", "submarca"], df, novedades)
    df["id_submarca"] = mapear(df, ["id_marca", "submarca"], ids)

    ids = asegurar(conn, s.producto, ["id_submarca", "producto"], df, novedades)
    df["id_producto"] = mapear(df, ["id_submarca", "producto"], ids)
    return df


# Dimensiones propias de cada medio: (tabla, llaves en df, columnas extra, columna id destino)
DIMENSIONES_MEDIO = {
    "tv": [
        (s.tv_canal, ["canal"], [], "id_canal"),
        (s.tv_programa, ["programa"], [], "id_programa"),
        (s.tipo_spot, ["tipo_spot"], [], "id_tipo_spot"),
        (s.version, ["version"], [], "id_version"),
    ],
    "radio": [
        (s.radio_estacion, ["estacion", "localidad"], [], "id_estacion"),
        (s.tipo_spot, ["tipo_spot"], [], "id_tipo_spot"),
        (s.version, ["version"], [], "id_version"),
    ],
    "impreso": [(s.tipo_spot, ["tipo_spot"], [], "id_tipo_spot")],
    "digital": [(s.tipo_spot, ["tipo_spot"], [], "id_tipo_spot")],
}


def asegurar_dimensiones_medio(conn: Connection, medio: str, df: pd.DataFrame,
                               novedades: Novedades) -> pd.DataFrame:
    df = df.copy()
    if medio == "radio" and "localidad" in df:
        df["localidad"] = df["localidad"].fillna("NACIONAL")
    for tabla, llaves, extras, destino in DIMENSIONES_MEDIO[medio]:
        if not all(k in df for k in llaves):
            df[destino] = None
            continue
        ids = asegurar(conn, tabla, llaves, df, novedades, extras)
        df[destino] = mapear(df, llaves, ids)
    return df
