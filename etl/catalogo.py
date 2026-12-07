"""Carga del catálogo de filtros que entrega cada cliente (Excel) a su tabla de diccionario.

Catálogo estándar (DICCIONARIO_CATALOGADO), columnas:
    Categoria | Marca | Submarca | Producto | GrupoCliente | CategoriaCliente | MarcaCliente | Excluir

Catálogo extendido (DICCIONARIO_EXTENDIDO), columnas:
    Categoria | Marca | Submarca | Producto | MarcaDashboard | Grupo | Subgrupo |
    CompetenciaDe | TipoCompetencia | ConsiderarCompetencia | Excluir

Submarca/Producto vacíos significan "cualquiera" (comodín *). Las filas se identifican por
su llave: si la llave ya existe se actualiza, si no se inserta. Después se re-empata todo el
DICCIONARIO del cliente para que las vistas reflejen el catálogo nuevo de inmediato.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import pandas as pd
from sqlalchemy import select, update
from sqlalchemy.engine import Connection

from etl import schema as s
from etl.config import ClienteConfig
from etl.diccionario import recatalogar
from etl.normalize import construir_llave, normalizar_texto

COLUMNAS_ESTANDAR = {
    "Categoria": "categoria_origen", "Marca": "marca_origen", "Submarca": "submarca_origen",
    "Producto": "producto_origen", "GrupoCliente": "grupo_cliente",
    "CategoriaCliente": "categoria_cliente", "MarcaCliente": "marca_cliente", "Excluir": "excluir",
}
COLUMNAS_EXTENDIDO = {
    "Categoria": "categoria_origen", "Marca": "marca_origen", "Submarca": "submarca_origen",
    "Producto": "producto_origen", "MarcaDashboard": "marca_dashboard", "Grupo": "grupo",
    "Subgrupo": "subgrupo", "CompetenciaDe": "competencia_de", "TipoCompetencia": "tipo_competencia",
    "ConsiderarCompetencia": "considerar_competencia", "Excluir": "excluir",
}


@dataclass
class ResultadoCatalogo:
    insertadas: int
    actualizadas: int
    niveles: dict[str, int]


def _ids_existentes(conn: Connection, fila: dict) -> dict:
    """Ids de la jerarquía si ya existen (el catálogo no da de alta dimensiones)."""
    ids = {"id_categoria": None, "id_marca": None, "id_submarca": None, "id_producto": None}
    r = conn.execute(select(s.categoria.c.id_categoria)
                     .where(s.categoria.c.categoria == fila["categoria_origen"])).first()
    ids["id_categoria"] = r[0] if r else None
    r = conn.execute(select(s.marca.c.id_marca).where(s.marca.c.marca == fila["marca_origen"])).first()
    ids["id_marca"] = r[0] if r else None
    if ids["id_marca"] and fila.get("submarca_origen"):
        r = conn.execute(select(s.submarca.c.id_submarca).where(
            s.submarca.c.id_marca == ids["id_marca"],
            s.submarca.c.submarca == fila["submarca_origen"])).first()
        ids["id_submarca"] = r[0] if r else None
    if ids["id_submarca"] and fila.get("producto_origen"):
        r = conn.execute(select(s.producto.c.id_producto).where(
            s.producto.c.id_submarca == ids["id_submarca"],
            s.producto.c.producto == fila["producto_origen"])).first()
        ids["id_producto"] = r[0] if r else None
    return ids


def cargar_catalogo(conn: Connection, cliente: ClienteConfig, ruta: Path) -> ResultadoCatalogo:
    extendido = cliente.usa_diccionario_extendido
    mapeo = COLUMNAS_EXTENDIDO if extendido else COLUMNAS_ESTANDAR
    tabla = s.diccionario_extendido if extendido else s.diccionario_catalogado
    pk = tabla.c.id_extendido if extendido else tabla.c.id_catalogado

    df = pd.read_excel(ruta, dtype=object).rename(columns=lambda c: str(c).strip())
    faltan = {"Categoria", "Marca"} - set(df.columns)
    if faltan:
        raise ValueError(f"{ruta.name}: faltan columnas {sorted(faltan)}")
    df = df.rename(columns=mapeo)
    df = df[[v for v in mapeo.values() if v in df.columns]]

    existentes = dict(conn.execute(select(tabla.c.llave, pk).where(tabla.c.id_cliente == cliente.id_cliente)).all())
    insertadas = actualizadas = 0
    for registro in df.to_dict("records"):
        fila = {k: normalizar_texto(v) for k, v in registro.items()}
        if not fila.get("categoria_origen") or not fila.get("marca_origen"):
            continue
        llave = construir_llave(fila["categoria_origen"], fila["marca_origen"],
                                fila.get("submarca_origen"), fila.get("producto_origen"))
        fila["es_excluido"] = (fila.pop("excluir", None) or "NO") in {"SI", "S", "1", "TRUE", "X"}
        if "tipo_competencia" in fila and fila["tipo_competencia"]:
            fila["tipo_competencia"] = fila["tipo_competencia"][:1]  # DIRECTA -> D
        valores = {**fila, **_ids_existentes(conn, fila), "llave": llave, "id_cliente": cliente.id_cliente}
        if llave in existentes:
            conn.execute(update(tabla).where(pk == existentes[llave]).values(**valores))
            actualizadas += 1
        else:
            conn.execute(tabla.insert().values(**valores))
            existentes[llave] = None
            insertadas += 1

    return ResultadoCatalogo(insertadas, actualizadas, recatalogar(conn, cliente))
