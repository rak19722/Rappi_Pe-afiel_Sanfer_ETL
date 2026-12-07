"""Conexión, creación del esquema y datos semilla (clientes, medios, periodos)."""
from __future__ import annotations

from sqlalchemy import create_engine, event, select, insert, update
from sqlalchemy.engine import Connection, Engine

from etl import schema as s
from etl.config import ClienteConfig, Settings
from etl.periodos import Periodo
from etl.views import crear_vistas


def crear_engine(url: str) -> Engine:
    if url.startswith("mssql"):
        # fast_executemany: inserción masiva real con pyodbc (orden de magnitud más rápido).
        return create_engine(url, fast_executemany=True, future=True)
    engine = create_engine(url, future=True)
    if url.startswith("sqlite"):
        @event.listens_for(engine, "connect")
        def _fk_on(dbapi_conn, _):  # SQLite no valida llaves foráneas si no se le pide
            dbapi_conn.execute("PRAGMA foreign_keys = ON")
    return engine


def inicializar(engine: Engine, settings: Settings, clientes: list[ClienteConfig]) -> None:
    """Crea tablas faltantes, (re)crea vistas y sincroniza CLIENTE y MEDIO con la config."""
    s.metadata.create_all(engine)
    with engine.begin() as conn:
        crear_vistas(conn)
        for m in settings.medios.values():
            _upsert(conn, s.medio, "id_medio", m.id_medio, {"codigo": m.codigo, "medio": m.nombre})
        for c in clientes:
            sincronizar_cliente(conn, c)


def sincronizar_cliente(conn: Connection, c: ClienteConfig) -> None:
    _upsert(conn, s.cliente, "id_cliente", c.id_cliente, {
        "codigo": c.codigo, "nombre_cliente": c.nombre,
        "usa_diccionario_extendido": c.usa_diccionario_extendido, "activo": c.activo,
    })


def asegurar_periodo(conn: Connection, p: Periodo) -> None:
    existe = conn.execute(select(s.periodo.c.id_periodo).where(s.periodo.c.id_periodo == p.id)).first()
    if not existe:
        conn.execute(insert(s.periodo).values(
            id_periodo=p.id, year=p.year, month=p.month, month_name=p.month_name,
            fecha_inicio=p.inicio, fecha_fin=p.fin))


def _upsert(conn: Connection, tabla, pk: str, valor_pk, valores: dict) -> None:
    existe = conn.execute(select(tabla.c[pk]).where(tabla.c[pk] == valor_pk)).first()
    if existe:
        conn.execute(update(tabla).where(tabla.c[pk] == valor_pk).values(**valores))
    else:
        conn.execute(insert(tabla).values({pk: valor_pk, **valores}))
