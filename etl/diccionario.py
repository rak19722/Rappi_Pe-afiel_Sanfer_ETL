"""Diccionario de filtros por cliente.

Cada combinación categoría+marca+submarca+producto que aparece en los datos de un cliente
se registra una vez en DICCIONARIO y se empata contra el catálogo del cliente usando la
llave concatenada, de lo más específico a lo más general:

    1. COMPLETO         CATEGORIA|MARCA|SUBMARCA|PRODUCTO
    2. SUBMARCA         CATEGORIA|MARCA|SUBMARCA|*
    3. CATEGORIA_MARCA  CATEGORIA|MARCA|*|*
    4. SIN_MATCH        no está catalogada -> no se muestra y se reporta

Ejemplo (cliente de bebidas que solo quiere ver no alcohólicas):
    REFRESCOS|BURBUJA COLA|*|*            -> grupo "NO ALCOHOLICAS", es_excluido = 0
    CERVEZAS|MONTAÑA|*|*                  -> grupo "ALCOHOLICAS",    es_excluido = 1

El resultado se guarda como ids (id_catalogado / id_extendido); las vistas filtran por
esos ids y nunca comparan textos.
"""
from __future__ import annotations

from datetime import datetime

import pandas as pd
from sqlalchemy import select, update
from sqlalchemy.engine import Connection

from etl import schema as s
from etl.config import ClienteConfig
from etl.dimensiones import Novedades, asegurar, mapear
from etl.normalize import COMODIN, SEPARADOR_LLAVE

NIVELES = ("COMPLETO", "SUBMARCA", "CATEGORIA_MARCA")


def llaves_candidatas(categoria: str, marca: str, submarca: str, producto: str) -> list[tuple[str, str]]:
    return [
        ("COMPLETO", SEPARADOR_LLAVE.join([categoria, marca, submarca, producto])),
        ("SUBMARCA", SEPARADOR_LLAVE.join([categoria, marca, submarca, COMODIN])),
        ("CATEGORIA_MARCA", SEPARADOR_LLAVE.join([categoria, marca, COMODIN, COMODIN])),
    ]


def _catalogo(conn: Connection, cliente: ClienteConfig) -> tuple[str, dict[str, int]]:
    """{llave: id} del catálogo que aplica a este cliente."""
    if cliente.usa_diccionario_extendido:
        t, pk, columna = s.diccionario_extendido, s.diccionario_extendido.c.id_extendido, "id_extendido"
    else:
        t, pk, columna = s.diccionario_catalogado, s.diccionario_catalogado.c.id_catalogado, "id_catalogado"
    filas = conn.execute(select(t.c.llave, pk).where(t.c.id_cliente == cliente.id_cliente))
    return columna, {llave: id_ for llave, id_ in filas}


def empatar(catalogo: dict[str, int], categoria, marca, submarca, producto) -> tuple[str, int | None]:
    for nivel, llave in llaves_candidatas(categoria, marca, submarca, producto):
        if llave in catalogo:
            return nivel, catalogo[llave]
    return "SIN_MATCH", None


def asegurar_diccionario(conn: Connection, cliente: ClienteConfig, df: pd.DataFrame,
                         novedades: Novedades) -> pd.DataFrame:
    """Agrega id_diccionario a df (requiere los ids de la jerarquía de producto)."""
    df = df.copy()
    combos = df[["categoria", "marca", "submarca", "producto",
                 "id_categoria", "id_marca", "id_submarca", "id_producto"]].drop_duplicates(
        subset=["id_categoria", "id_producto"])
    columna, catalogo = _catalogo(conn, cliente)

    niveles, ids_cat = [], []
    for r in combos.itertuples(index=False):
        nivel, id_cat = empatar(catalogo, r.categoria, r.marca, r.submarca, r.producto)
        niveles.append(nivel)
        ids_cat.append(id_cat)
    combos = combos.assign(id_cliente=cliente.id_cliente, match_categoria_marca=niveles,
                           **{columna: ids_cat})

    nov_local = Novedades()  # asegurar() reporta ids; aquí se reporta la combinación legible
    ids = asegurar(conn, s.diccionario, ["id_cliente", "id_categoria", "id_producto"], combos,
                   nov_local, extras=["id_marca", "id_submarca", "match_categoria_marca", columna])
    if nov_local.por_tabla.get("DICCIONARIO"):
        nuevos = {str(v) for v in nov_local.por_tabla["DICCIONARIO"]}  # id_producto de los nuevos
        for r, nivel in zip(combos.itertuples(index=False), niveles):
            if str(r.id_producto) in nuevos:
                novedades.agregar("DICCIONARIO", [
                    f"{r.categoria}|{r.marca}|{r.submarca}|{r.producto} -> {nivel}"])

    df["id_cliente"] = cliente.id_cliente
    df["id_diccionario"] = mapear(df, ["id_cliente", "id_categoria", "id_producto"], ids)
    return df


def recatalogar(conn: Connection, cliente: ClienteConfig) -> dict[str, int]:
    """Vuelve a empatar todo el DICCIONARIO del cliente (después de cargar un catálogo nuevo).

    Devuelve cuántas combinaciones quedaron en cada nivel de match.
    """
    columna, catalogo = _catalogo(conn, cliente)
    q = (
        select(s.diccionario.c.id_diccionario, s.categoria.c.categoria, s.marca.c.marca,
               s.submarca.c.submarca, s.producto.c.producto)
        .join(s.categoria, s.categoria.c.id_categoria == s.diccionario.c.id_categoria)
        .join(s.marca, s.marca.c.id_marca == s.diccionario.c.id_marca)
        .join(s.submarca, s.submarca.c.id_submarca == s.diccionario.c.id_submarca)
        .join(s.producto, s.producto.c.id_producto == s.diccionario.c.id_producto)
        .where(s.diccionario.c.id_cliente == cliente.id_cliente)
    )
    conteo = {n: 0 for n in (*NIVELES, "SIN_MATCH")}
    ahora = datetime.now()
    for id_dic, cat, mar, sub, prod in conn.execute(q).all():
        nivel, id_cat = empatar(catalogo, cat, mar, sub, prod)
        conteo[nivel] += 1
        conn.execute(
            update(s.diccionario)
            .where(s.diccionario.c.id_diccionario == id_dic)
            .values({columna: id_cat, "match_categoria_marca": nivel, "fecha_actualizacion": ahora})
        )
    return conteo


def combinaciones_sin_match(conn: Connection, id_cliente: int) -> list[str]:
    q = (
        select(s.categoria.c.categoria, s.marca.c.marca, s.submarca.c.submarca, s.producto.c.producto)
        .join(s.categoria, s.categoria.c.id_categoria == s.diccionario.c.id_categoria)
        .join(s.marca, s.marca.c.id_marca == s.diccionario.c.id_marca)
        .join(s.submarca, s.submarca.c.id_submarca == s.diccionario.c.id_submarca)
        .join(s.producto, s.producto.c.id_producto == s.diccionario.c.id_producto)
        .where(s.diccionario.c.id_cliente == id_cliente,
               s.diccionario.c.match_categoria_marca == "SIN_MATCH")
        .order_by(s.categoria.c.categoria, s.marca.c.marca)
    )
    return [SEPARADOR_LLAVE.join(r) for r in conn.execute(q)]
