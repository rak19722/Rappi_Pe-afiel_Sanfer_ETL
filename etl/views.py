"""Vistas de consumo (dashboards / Power BI).

Todas las vistas por medio pasan por vw_diccionario_visible, que decide con ids (no con
textos) qué combinaciones de producto puede ver cada cliente. El SQL es portable entre
SQL Server y SQLite para que la demo y los tests usen exactamente las mismas vistas.
"""
from __future__ import annotations

from sqlalchemy import text
from sqlalchemy.engine import Connection

VW_DICCIONARIO_VISIBLE = """
CREATE VIEW vw_diccionario_visible AS
SELECT
    d.id_diccionario,
    d.id_cliente,
    d.match_categoria_marca,
    CASE
        WHEN c.usa_diccionario_extendido = 1 THEN
            CASE WHEN e.id_extendido IS NOT NULL AND e.es_excluido = 0 THEN 1 ELSE 0 END
        ELSE
            CASE WHEN dc.id_catalogado IS NOT NULL AND dc.es_excluido = 0 THEN 1 ELSE 0 END
    END                                               AS es_visible,
    cat.categoria,
    cat.sector,
    m.marca,
    m.compania,
    sm.submarca,
    p.producto,
    COALESCE(e.grupo, dc.grupo_cliente)               AS grupo_cliente,
    COALESCE(dc.categoria_cliente, cat.categoria)     AS categoria_cliente,
    COALESCE(e.marca_dashboard, dc.marca_cliente, m.marca) AS marca_cliente,
    e.subgrupo,
    e.competencia_de,
    e.tipo_competencia,
    e.considerar_competencia
FROM DICCIONARIO d
JOIN CLIENTE   c   ON c.id_cliente    = d.id_cliente
JOIN CATEGORIA cat ON cat.id_categoria = d.id_categoria
JOIN MARCA     m   ON m.id_marca      = d.id_marca
JOIN SUBMARCA  sm  ON sm.id_submarca  = d.id_submarca
JOIN PRODUCTO  p   ON p.id_producto   = d.id_producto
LEFT JOIN DICCIONARIO_CATALOGADO dc ON dc.id_catalogado = d.id_catalogado
LEFT JOIN DICCIONARIO_EXTENDIDO  e  ON e.id_extendido   = d.id_extendido
"""

# Columnas comunes que todas las vistas por medio exponen (mismo orden => UNION ALL simple).
_COMUNES = """
    cl.id_cliente, cl.nombre_cliente AS cliente,
    pe.id_periodo, pe.year, pe.month, pe.month_name,
    f.fecha,
    dv.categoria, dv.sector, dv.marca, dv.compania, dv.submarca, dv.producto,
    dv.grupo_cliente, dv.categoria_cliente, dv.marca_cliente,
"""

_JOIN_COMUNES = """
JOIN CLIENTE cl ON cl.id_cliente = f.id_cliente
JOIN PERIODO pe ON pe.id_periodo = f.id_periodo
JOIN vw_diccionario_visible dv ON dv.id_diccionario = f.id_diccionario AND dv.es_visible = 1
"""

VW_TV = f"""
CREATE VIEW vw_tv AS
SELECT {_COMUNES}
    'TV' AS medio,
    can.canal AS vehiculo,
    f.id_tv_spot, can.tipo_tv, can.televisora, pr.programa,
    ts.tipo_spot, v.version, f.duracion_seg,
    f.inserciones, f.inversion
FROM TV_SPOT f
{_JOIN_COMUNES}
JOIN TV_CANAL can        ON can.id_canal   = f.id_canal
LEFT JOIN TV_PROGRAMA pr ON pr.id_programa = f.id_programa
LEFT JOIN TIPO_SPOT ts   ON ts.id_tipo_spot = f.id_tipo_spot
LEFT JOIN VERSION v      ON v.id_version   = f.id_version
"""

VW_RADIO = f"""
CREATE VIEW vw_radio AS
SELECT {_COMUNES}
    'RADIO' AS medio,
    es.estacion AS vehiculo,
    es.localidad, f.campana, f.cobertura,
    ts.tipo_spot, v.version, f.duracion_seg, f.duracion_total, f.tarifa,
    f.inserciones, f.inversion
FROM RADIO f
{_JOIN_COMUNES}
JOIN RADIO_ESTACION es ON es.id_estacion = f.id_estacion
LEFT JOIN TIPO_SPOT ts ON ts.id_tipo_spot = f.id_tipo_spot
LEFT JOIN VERSION v    ON v.id_version   = f.id_version
"""

VW_IMPRESO = f"""
CREATE VIEW vw_impreso AS
SELECT {_COMUNES}
    'IMPRESO' AS medio,
    f.publicacion AS vehiculo,
    f.medio_impreso, ts.tipo_spot,
    1 AS inserciones, f.inversion
FROM IMPRESO f
{_JOIN_COMUNES}
LEFT JOIN TIPO_SPOT ts ON ts.id_tipo_spot = f.id_tipo_spot
"""

VW_DIGITAL = f"""
CREATE VIEW vw_digital AS
SELECT {_COMUNES}
    'DIGITAL' AS medio,
    f.canal AS vehiculo,
    f.sitio_web, f.editor, ts.tipo_spot, f.dispositivo, f.pais, f.campana,
    f.version_texto, f.impacto, f.valorizacion_usd,
    f.inserciones, f.inversion
FROM DIGITAL f
{_JOIN_COMUNES}
LEFT JOIN TIPO_SPOT ts ON ts.id_tipo_spot = f.id_tipo_spot
"""

_COLS_UNIVERSAL = """
    id_cliente, cliente, id_periodo, year, month, month_name, fecha,
    categoria, sector, marca, compania, submarca, producto,
    grupo_cliente, categoria_cliente, marca_cliente,
    medio, vehiculo, inserciones, inversion
"""

VW_BASE_UNIVERSAL = f"""
CREATE VIEW vw_base_universal AS
SELECT {_COLS_UNIVERSAL} FROM vw_tv
UNION ALL SELECT {_COLS_UNIVERSAL} FROM vw_radio
UNION ALL SELECT {_COLS_UNIVERSAL} FROM vw_impreso
UNION ALL SELECT {_COLS_UNIVERSAL} FROM vw_digital
"""

# Formato largo: una fila por spot x target (para análisis de audiencia).
VW_TV_TARGETS = """
CREATE VIEW vw_tv_targets AS
SELECT
    t.id_cliente, t.cliente, t.id_periodo, t.year, t.month, t.fecha,
    t.marca_cliente, t.producto, t.vehiculo AS canal, t.programa,
    t.id_tv_spot, tg.target, r.rating_pct, r.rating_miles,
    t.inserciones, t.inversion
FROM vw_tv t
JOIN TV_RATING r  ON r.id_tv_spot = t.id_tv_spot
JOIN TV_TARGET tg ON tg.id_target = r.id_target
"""

# Formato ancho: una fila por spot con los targets principales como columnas.
VW_TV_UNIFICADA = """
CREATE VIEW vw_tv_unificada AS
SELECT
    t.id_cliente, t.cliente, t.id_periodo, t.year, t.month, t.fecha,
    t.categoria, t.marca, t.submarca, t.producto,
    t.grupo_cliente, t.marca_cliente,
    t.vehiculo AS canal, t.programa, t.tipo_spot, t.version, t.duracion_seg,
    t.id_tv_spot, t.inserciones, t.inversion,
    MAX(CASE WHEN tg.target = 'HOGARES'      THEN r.rating_pct END) AS rtg_hogares,
    MAX(CASE WHEN tg.target = 'PERSONAS 18+' THEN r.rating_pct END) AS rtg_personas_18,
    CASE WHEN t.duracion_seg > 0 THEN t.inversion * 20.0 / t.duracion_seg END AS inversion_equiv_20s
FROM vw_tv t
LEFT JOIN TV_RATING r  ON r.id_tv_spot = t.id_tv_spot
LEFT JOIN TV_TARGET tg ON tg.id_target = r.id_target
GROUP BY
    t.id_cliente, t.cliente, t.id_periodo, t.year, t.month, t.fecha,
    t.categoria, t.marca, t.submarca, t.producto,
    t.grupo_cliente, t.marca_cliente,
    t.vehiculo, t.programa, t.tipo_spot, t.version, t.duracion_seg,
    t.id_tv_spot, t.inserciones, t.inversion
"""

# Orden de creación (las de abajo dependen de las de arriba).
VISTAS = {
    "vw_diccionario_visible": VW_DICCIONARIO_VISIBLE,
    "vw_tv": VW_TV,
    "vw_radio": VW_RADIO,
    "vw_impreso": VW_IMPRESO,
    "vw_digital": VW_DIGITAL,
    "vw_base_universal": VW_BASE_UNIVERSAL,
    "vw_tv_targets": VW_TV_TARGETS,
    "vw_tv_unificada": VW_TV_UNIFICADA,
}


def crear_vistas(conn: Connection) -> None:
    """(Re)crea todas las vistas. Se borran en orden inverso por las dependencias."""
    for nombre in reversed(list(VISTAS)):
        conn.execute(text(f"DROP VIEW IF EXISTS {nombre}"))
    for ddl in VISTAS.values():
        conn.execute(text(ddl))
