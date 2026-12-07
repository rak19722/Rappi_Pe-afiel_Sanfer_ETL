"""Modelo relacional (3FN) de la base de monitoreo publicitario.

Se define una sola vez con SQLAlchemy Core para poder:
  * crear la base en SQL Server / Azure SQL (producción), y
  * crear la misma base en SQLite (demo local y tests).

Grupos de tablas (22 en total):
  Catálogos generales ..... CLIENTE, MEDIO, PERIODO
  Jerarquía de producto ... CATEGORIA, MARCA, SUBMARCA, PRODUCTO
  Diccionario de filtros .. DICCIONARIO, DICCIONARIO_CATALOGADO, DICCIONARIO_EXTENDIDO
  Control de carga ........ ARCHIVO
  Dimensiones por medio ... TIPO_SPOT, VERSION, TV_CANAL, TV_PROGRAMA, TV_TARGET, RADIO_ESTACION
  Hechos .................. TV_SPOT, TV_RATING, RADIO, IMPRESO, DIGITAL
"""
from __future__ import annotations

from sqlalchemy import (
    BigInteger,
    Boolean,
    CHAR,
    Column,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    MetaData,
    Numeric,
    SmallInteger,
    String,
    Table,
    Unicode,
    UniqueConstraint,
    Index,
    func,
)
from sqlalchemy.dialects import mssql

metadata = MetaData()

# SQLite solo autoincrementa columnas INTEGER; en SQL Server se usan los tipos reales.
BigId = BigInteger().with_variant(Integer, "sqlite")
SmallId = SmallInteger().with_variant(Integer, "sqlite")

DINERO = Numeric(19, 4)
# DATETIME2 en SQL Server (más preciso y estándar actual); DateTime genérico en los demás.
FechaHora = DateTime().with_variant(mssql.DATETIME2(), "mssql")
Fecha = Date().with_variant(mssql.DATE(), "mssql")
MedioId = SmallInteger().with_variant(mssql.TINYINT(), "mssql")


def _alta():
    return Column("fecha_alta", FechaHora, nullable=False, server_default=func.current_timestamp())


def _insercion():
    return Column("fecha_insercion", FechaHora, nullable=False, server_default=func.current_timestamp())


# --------------------------------------------------------------------------- catálogos generales
cliente = Table(
    "CLIENTE", metadata,
    Column("id_cliente", SmallInteger, primary_key=True, autoincrement=False),
    Column("codigo", String(50), nullable=False, unique=True),
    Column("nombre_cliente", Unicode(100), nullable=False),
    Column("usa_diccionario_extendido", Boolean, nullable=False, default=False),
    Column("activo", Boolean, nullable=False, default=True),
    _insercion(),
)

medio = Table(
    "MEDIO", metadata,
    Column("id_medio", MedioId, primary_key=True, autoincrement=False),
    Column("codigo", String(10), nullable=False, unique=True),
    Column("medio", Unicode(30), nullable=False),
    _insercion(),
)

periodo = Table(
    "PERIODO", metadata,
    Column("id_periodo", Integer, primary_key=True, autoincrement=False),  # YYYYMM, p. ej. 202608
    Column("year", SmallInteger, nullable=False),
    Column("month", SmallInteger, nullable=False),
    Column("month_name", Unicode(15), nullable=False),
    Column("fecha_inicio", Fecha, nullable=False),
    Column("fecha_fin", Fecha, nullable=False),
    _insercion(),
    UniqueConstraint("year", "month", name="uq_periodo_year_month"),
)

# --------------------------------------------------------------------------- jerarquía de producto
categoria = Table(
    "CATEGORIA", metadata,
    Column("id_categoria", Integer, primary_key=True),
    Column("categoria", Unicode(150), nullable=False, unique=True),
    Column("sector", Unicode(150)),
    Column("subsector", Unicode(150)),
    _alta(),
)

marca = Table(
    "MARCA", metadata,
    Column("id_marca", Integer, primary_key=True),
    Column("marca", Unicode(150), nullable=False, unique=True),
    Column("compania", Unicode(200)),
    _alta(),
)

submarca = Table(
    "SUBMARCA", metadata,
    Column("id_submarca", Integer, primary_key=True),
    Column("id_marca", Integer, ForeignKey("MARCA.id_marca"), nullable=False),
    Column("submarca", Unicode(150), nullable=False),
    _alta(),
    UniqueConstraint("id_marca", "submarca", name="uq_submarca"),
)

producto = Table(
    "PRODUCTO", metadata,
    Column("id_producto", Integer, primary_key=True),
    Column("id_submarca", Integer, ForeignKey("SUBMARCA.id_submarca"), nullable=False),
    Column("producto", Unicode(200), nullable=False),
    _alta(),
    UniqueConstraint("id_submarca", "producto", name="uq_producto"),
)

# --------------------------------------------------------------------------- diccionario de filtros
# Catálogo que entrega cada cliente: qué combinación categoría+marca+submarca+producto
# se muestra en sus vistas y con qué nombres "de cliente". La llave concatenada solo se
# usa al cargar; las vistas filtran por ids (más barato que comparar textos de 700 chars).
diccionario_catalogado = Table(
    "DICCIONARIO_CATALOGADO", metadata,
    Column("id_catalogado", Integer, primary_key=True),
    Column("id_cliente", SmallInteger, ForeignKey("CLIENTE.id_cliente"), nullable=False),
    Column("llave", Unicode(700), nullable=False),
    Column("id_categoria", Integer, ForeignKey("CATEGORIA.id_categoria")),
    Column("id_marca", Integer, ForeignKey("MARCA.id_marca")),
    Column("id_submarca", Integer, ForeignKey("SUBMARCA.id_submarca")),
    Column("id_producto", Integer, ForeignKey("PRODUCTO.id_producto")),
    Column("categoria_origen", Unicode(200)),
    Column("marca_origen", Unicode(255)),
    Column("submarca_origen", Unicode(200)),
    Column("producto_origen", Unicode(250)),
    Column("grupo_cliente", Unicode(120)),
    Column("categoria_cliente", Unicode(200)),
    Column("marca_cliente", Unicode(200)),
    Column("es_excluido", Boolean, nullable=False, default=False),
    Column("fecha_carga", FechaHora, nullable=False, server_default=func.current_timestamp()),
    UniqueConstraint("id_cliente", "llave", name="uq_catalogado_llave"),
)

# Excepción: un cliente con reglas propias (grupo/subgrupo, competencia) que no caben en el
# catálogo estándar. En la base original esta tabla llevaba el nombre del cliente.
diccionario_extendido = Table(
    "DICCIONARIO_EXTENDIDO", metadata,
    Column("id_extendido", Integer, primary_key=True),
    Column("id_cliente", SmallInteger, ForeignKey("CLIENTE.id_cliente"), nullable=False),
    Column("llave", Unicode(700), nullable=False),
    Column("llave_vieja", Unicode(700)),
    Column("id_categoria", Integer, ForeignKey("CATEGORIA.id_categoria")),
    Column("id_marca", Integer, ForeignKey("MARCA.id_marca")),
    Column("id_submarca", Integer, ForeignKey("SUBMARCA.id_submarca")),
    Column("id_producto", Integer, ForeignKey("PRODUCTO.id_producto")),
    Column("categoria_origen", Unicode(150)),
    Column("marca_origen", Unicode(150)),
    Column("submarca_origen", Unicode(150)),
    Column("producto_origen", Unicode(200)),
    Column("marca_dashboard", Unicode(150)),
    Column("grupo", Unicode(100)),
    Column("subgrupo", Unicode(100)),
    Column("competencia_de", Unicode(100)),
    Column("tipo_competencia", Unicode(2)),          # D = directa, I = indirecta
    Column("considerar_competencia", Unicode(2)),    # SI / NO
    Column("es_excluido", Boolean, nullable=False, default=False),
    Column("fecha_carga", FechaHora, nullable=False, server_default=func.current_timestamp()),
    UniqueConstraint("id_cliente", "llave", name="uq_extendido_llave"),
)

# Una fila por combinación de producto que realmente apareció en los datos de un cliente.
# Los hechos apuntan aquí (id_diccionario) y aquí se resuelve si la combinación es visible.
diccionario = Table(
    "DICCIONARIO", metadata,
    Column("id_diccionario", Integer, primary_key=True),
    Column("id_cliente", SmallInteger, ForeignKey("CLIENTE.id_cliente"), nullable=False),
    Column("id_categoria", Integer, ForeignKey("CATEGORIA.id_categoria"), nullable=False),
    Column("id_marca", Integer, ForeignKey("MARCA.id_marca"), nullable=False),
    Column("id_submarca", Integer, ForeignKey("SUBMARCA.id_submarca"), nullable=False),
    Column("id_producto", Integer, ForeignKey("PRODUCTO.id_producto"), nullable=False),
    Column("id_catalogado", Integer, ForeignKey("DICCIONARIO_CATALOGADO.id_catalogado")),
    Column("id_extendido", Integer, ForeignKey("DICCIONARIO_EXTENDIDO.id_extendido")),
    Column("match_categoria_marca", String(20), nullable=False, default="SIN_MATCH"),
    _alta(),
    Column("fecha_actualizacion", FechaHora),
    UniqueConstraint("id_cliente", "id_categoria", "id_producto", name="uq_diccionario_combo"),
)

# --------------------------------------------------------------------------- control de carga
archivo = Table(
    "ARCHIVO", metadata,
    Column("id_archivo", Integer, primary_key=True),
    Column("id_cliente", SmallInteger, ForeignKey("CLIENTE.id_cliente"), nullable=False),
    Column("id_periodo", Integer, ForeignKey("PERIODO.id_periodo"), nullable=False),
    Column("id_medio", MedioId, ForeignKey("MEDIO.id_medio"), nullable=False),
    Column("nombre_archivo", Unicode(260), nullable=False),
    Column("ruta_relativa", Unicode(500), nullable=False),
    Column("hash_archivo", CHAR(64), nullable=False),
    Column("filas_archivo", Integer, nullable=False, default=0),
    Column("filas_leidas", Integer, nullable=False, default=0),
    Column("filas_cargadas", Integer, nullable=False, default=0),
    Column("filas_rechazadas", Integer, nullable=False, default=0),
    Column("filas_excluidas", Integer, nullable=False, default=0),
    Column("filas_duplicadas", Integer, nullable=False, default=0),
    Column("estado", String(20), nullable=False),  # CARGANDO | CARGADO | ERROR | REEMPLAZADO
    Column("mensaje_error", Unicode(2000)),
    Column("fecha_carga", FechaHora, nullable=False, server_default=func.current_timestamp()),
    Index("ix_archivo_hash", "hash_archivo"),
    Index("ix_archivo_cliente_periodo_medio", "id_cliente", "id_periodo", "id_medio"),
)

# --------------------------------------------------------------------------- dimensiones por medio
tipo_spot = Table(
    "TIPO_SPOT", metadata,
    Column("id_tipo_spot", SmallId, primary_key=True),
    Column("tipo_spot", Unicode(60), nullable=False, unique=True),
    _alta(),
)

version = Table(
    "VERSION", metadata,
    Column("id_version", Integer, primary_key=True),
    Column("version", Unicode(500), nullable=False, unique=True),
    _alta(),
)

tv_canal = Table(
    "TV_CANAL", metadata,
    Column("id_canal", SmallId, primary_key=True),
    Column("canal", Unicode(100), nullable=False, unique=True),
    Column("tipo_tv", String(12)),
    Column("televisora", Unicode(50)),
    _alta(),
)

tv_programa = Table(
    "TV_PROGRAMA", metadata,
    Column("id_programa", Integer, primary_key=True),
    Column("programa", Unicode(300), nullable=False, unique=True),
    _alta(),
)

tv_target = Table(
    "TV_TARGET", metadata,
    Column("id_target", SmallId, primary_key=True),
    Column("target", Unicode(100), nullable=False, unique=True),
    _alta(),
)

radio_estacion = Table(
    "RADIO_ESTACION", metadata,
    Column("id_estacion", SmallId, primary_key=True),
    Column("estacion", Unicode(200), nullable=False),
    Column("localidad", Unicode(100), nullable=False),
    _alta(),
    UniqueConstraint("estacion", "localidad", name="uq_estacion_localidad"),
)


# --------------------------------------------------------------------------- hechos
def _columnas_hecho():
    """Columnas comunes a todas las tablas de hechos."""
    return [
        Column("id_cliente", SmallInteger, ForeignKey("CLIENTE.id_cliente"), nullable=False),
        Column("id_periodo", Integer, ForeignKey("PERIODO.id_periodo"), nullable=False),
        Column("id_diccionario", Integer, ForeignKey("DICCIONARIO.id_diccionario"), nullable=False),
        Column("id_archivo", Integer, ForeignKey("ARCHIVO.id_archivo"), nullable=False),
        Column("fila_origen", Integer, nullable=False),  # fila del Excel: trazabilidad y deduplicación
        Column("fecha", Fecha, nullable=False),
    ]


tv_spot = Table(
    "TV_SPOT", metadata,
    Column("id_tv_spot", Integer, primary_key=True),
    *_columnas_hecho(),
    Column("id_canal", SmallInteger, ForeignKey("TV_CANAL.id_canal"), nullable=False),
    Column("id_programa", Integer, ForeignKey("TV_PROGRAMA.id_programa")),
    Column("id_tipo_spot", SmallInteger, ForeignKey("TIPO_SPOT.id_tipo_spot")),
    Column("id_version", Integer, ForeignKey("VERSION.id_version")),
    Column("duracion_seg", SmallInteger),
    Column("inserciones", Integer, nullable=False, default=1),
    Column("inversion", DINERO, nullable=False),
    _insercion(),
    UniqueConstraint("id_archivo", "fila_origen", name="uq_tv_spot_origen"),
    Index("ix_tv_spot_cliente_periodo", "id_cliente", "id_periodo"),
)

tv_rating = Table(
    "TV_RATING", metadata,
    Column("id_tv_rating", BigId, primary_key=True),
    Column("id_tv_spot", Integer, ForeignKey("TV_SPOT.id_tv_spot"), nullable=False),
    Column("id_target", SmallInteger, ForeignKey("TV_TARGET.id_target"), nullable=False),
    Column("id_archivo", Integer, ForeignKey("ARCHIVO.id_archivo"), nullable=False),
    Column("rating_pct", Numeric(9, 2)),
    Column("rating_miles", Numeric(12, 2)),
    UniqueConstraint("id_tv_spot", "id_target", name="uq_tv_rating"),
)

radio = Table(
    "RADIO", metadata,
    Column("id_radio", Integer, primary_key=True),
    *_columnas_hecho(),
    Column("id_estacion", SmallInteger, ForeignKey("RADIO_ESTACION.id_estacion"), nullable=False),
    Column("id_tipo_spot", SmallInteger, ForeignKey("TIPO_SPOT.id_tipo_spot")),
    Column("id_version", Integer, ForeignKey("VERSION.id_version")),
    Column("campana", Unicode(300)),
    Column("cobertura", Unicode(60)),
    Column("inserciones", Integer, nullable=False, default=1),
    Column("duracion_seg", SmallInteger),
    Column("duracion_total", Integer),
    Column("tarifa", DINERO),
    Column("inversion", DINERO, nullable=False),
    _insercion(),
    UniqueConstraint("id_archivo", "fila_origen", name="uq_radio_origen"),
    Index("ix_radio_cliente_periodo", "id_cliente", "id_periodo"),
)

impreso = Table(
    "IMPRESO", metadata,
    Column("id_impreso", Integer, primary_key=True),
    *_columnas_hecho(),
    Column("publicacion", Unicode(150), nullable=False),
    Column("medio_impreso", Unicode(30)),
    Column("id_tipo_spot", SmallInteger, ForeignKey("TIPO_SPOT.id_tipo_spot")),
    Column("inversion", DINERO, nullable=False),
    _insercion(),
    UniqueConstraint("id_archivo", "fila_origen", name="uq_impreso_origen"),
    Index("ix_impreso_cliente_periodo", "id_cliente", "id_periodo"),
)

digital = Table(
    "DIGITAL", metadata,
    Column("id_digital", Integer, primary_key=True),
    *_columnas_hecho(),
    Column("canal", Unicode(200), nullable=False),
    Column("sitio_web", Unicode(200)),
    Column("editor", Unicode(200)),
    Column("id_tipo_spot", SmallInteger, ForeignKey("TIPO_SPOT.id_tipo_spot")),
    Column("dispositivo", Unicode(60)),
    Column("pais", Unicode(100)),
    Column("campana", Unicode(500)),
    Column("version_texto", Unicode(1000)),
    Column("impacto", BigInteger),
    Column("inserciones", BigInteger),
    Column("inversion", DINERO, nullable=False),
    Column("valorizacion_usd", Numeric(19, 6)),
    _insercion(),
    UniqueConstraint("id_archivo", "fila_origen", name="uq_digital_origen"),
    Index("ix_digital_cliente_periodo", "id_cliente", "id_periodo"),
)

# Tabla de hechos principal de cada medio (la que se valida y deduplica por fila_origen).
TABLA_HECHOS = {"tv": tv_spot, "radio": radio, "impreso": impreso, "digital": digital}
