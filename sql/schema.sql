-- Generado con: python -m etl ddl --dialecto mssql

CREATE TABLE [CATEGORIA] (
	id_categoria INTEGER NOT NULL IDENTITY, 
	categoria NVARCHAR(150) NOT NULL, 
	sector NVARCHAR(150) NULL, 
	subsector NVARCHAR(150) NULL, 
	fecha_alta DATETIME2 NOT NULL DEFAULT CURRENT_TIMESTAMP, 
	PRIMARY KEY (id_categoria), 
	UNIQUE (categoria)
)
GO

CREATE TABLE [CLIENTE] (
	id_cliente SMALLINT NOT NULL, 
	codigo VARCHAR(50) NOT NULL, 
	nombre_cliente NVARCHAR(100) NOT NULL, 
	usa_diccionario_extendido BIT NOT NULL, 
	activo BIT NOT NULL, 
	fecha_insercion DATETIME2 NOT NULL DEFAULT CURRENT_TIMESTAMP, 
	PRIMARY KEY (id_cliente), 
	UNIQUE (codigo)
)
GO

CREATE TABLE [MARCA] (
	id_marca INTEGER NOT NULL IDENTITY, 
	marca NVARCHAR(150) NOT NULL, 
	compania NVARCHAR(200) NULL, 
	fecha_alta DATETIME2 NOT NULL DEFAULT CURRENT_TIMESTAMP, 
	PRIMARY KEY (id_marca), 
	UNIQUE (marca)
)
GO

CREATE TABLE [MEDIO] (
	id_medio TINYINT NOT NULL, 
	codigo VARCHAR(10) NOT NULL, 
	medio NVARCHAR(30) NOT NULL, 
	fecha_insercion DATETIME2 NOT NULL DEFAULT CURRENT_TIMESTAMP, 
	PRIMARY KEY (id_medio), 
	UNIQUE (codigo)
)
GO

CREATE TABLE [PERIODO] (
	id_periodo INTEGER NOT NULL, 
	year SMALLINT NOT NULL, 
	month SMALLINT NOT NULL, 
	month_name NVARCHAR(15) NOT NULL, 
	fecha_inicio DATE NOT NULL, 
	fecha_fin DATE NOT NULL, 
	fecha_insercion DATETIME2 NOT NULL DEFAULT CURRENT_TIMESTAMP, 
	PRIMARY KEY (id_periodo), 
	CONSTRAINT uq_periodo_year_month UNIQUE (year, month)
)
GO

CREATE TABLE [RADIO_ESTACION] (
	id_estacion SMALLINT NOT NULL IDENTITY, 
	estacion NVARCHAR(200) NOT NULL, 
	localidad NVARCHAR(100) NOT NULL, 
	fecha_alta DATETIME2 NOT NULL DEFAULT CURRENT_TIMESTAMP, 
	PRIMARY KEY (id_estacion), 
	CONSTRAINT uq_estacion_localidad UNIQUE (estacion, localidad)
)
GO

CREATE TABLE [TIPO_SPOT] (
	id_tipo_spot SMALLINT NOT NULL IDENTITY, 
	tipo_spot NVARCHAR(60) NOT NULL, 
	fecha_alta DATETIME2 NOT NULL DEFAULT CURRENT_TIMESTAMP, 
	PRIMARY KEY (id_tipo_spot), 
	UNIQUE (tipo_spot)
)
GO

CREATE TABLE [TV_CANAL] (
	id_canal SMALLINT NOT NULL IDENTITY, 
	canal NVARCHAR(100) NOT NULL, 
	tipo_tv VARCHAR(12) NULL, 
	televisora NVARCHAR(50) NULL, 
	fecha_alta DATETIME2 NOT NULL DEFAULT CURRENT_TIMESTAMP, 
	PRIMARY KEY (id_canal), 
	UNIQUE (canal)
)
GO

CREATE TABLE [TV_PROGRAMA] (
	id_programa INTEGER NOT NULL IDENTITY, 
	programa NVARCHAR(300) NOT NULL, 
	fecha_alta DATETIME2 NOT NULL DEFAULT CURRENT_TIMESTAMP, 
	PRIMARY KEY (id_programa), 
	UNIQUE (programa)
)
GO

CREATE TABLE [TV_TARGET] (
	id_target SMALLINT NOT NULL IDENTITY, 
	target NVARCHAR(100) NOT NULL, 
	fecha_alta DATETIME2 NOT NULL DEFAULT CURRENT_TIMESTAMP, 
	PRIMARY KEY (id_target), 
	UNIQUE (target)
)
GO

CREATE TABLE [VERSION] (
	id_version INTEGER NOT NULL IDENTITY, 
	version NVARCHAR(500) NOT NULL, 
	fecha_alta DATETIME2 NOT NULL DEFAULT CURRENT_TIMESTAMP, 
	PRIMARY KEY (id_version), 
	UNIQUE (version)
)
GO

CREATE TABLE [ARCHIVO] (
	id_archivo INTEGER NOT NULL IDENTITY, 
	id_cliente SMALLINT NOT NULL, 
	id_periodo INTEGER NOT NULL, 
	id_medio TINYINT NOT NULL, 
	nombre_archivo NVARCHAR(260) NOT NULL, 
	ruta_relativa NVARCHAR(500) NOT NULL, 
	hash_archivo CHAR(64) NOT NULL, 
	filas_archivo INTEGER NOT NULL, 
	filas_leidas INTEGER NOT NULL, 
	filas_cargadas INTEGER NOT NULL, 
	filas_rechazadas INTEGER NOT NULL, 
	filas_excluidas INTEGER NOT NULL, 
	filas_duplicadas INTEGER NOT NULL, 
	estado VARCHAR(20) NOT NULL, 
	mensaje_error NVARCHAR(2000) NULL, 
	fecha_carga DATETIME2 NOT NULL DEFAULT CURRENT_TIMESTAMP, 
	PRIMARY KEY (id_archivo), 
	FOREIGN KEY(id_cliente) REFERENCES [CLIENTE] (id_cliente), 
	FOREIGN KEY(id_periodo) REFERENCES [PERIODO] (id_periodo), 
	FOREIGN KEY(id_medio) REFERENCES [MEDIO] (id_medio)
)
GO

CREATE INDEX ix_archivo_hash ON [ARCHIVO] (hash_archivo)
GO

CREATE INDEX ix_archivo_cliente_periodo_medio ON [ARCHIVO] (id_cliente, id_periodo, id_medio)
GO

CREATE TABLE [SUBMARCA] (
	id_submarca INTEGER NOT NULL IDENTITY, 
	id_marca INTEGER NOT NULL, 
	submarca NVARCHAR(150) NOT NULL, 
	fecha_alta DATETIME2 NOT NULL DEFAULT CURRENT_TIMESTAMP, 
	PRIMARY KEY (id_submarca), 
	CONSTRAINT uq_submarca UNIQUE (id_marca, submarca), 
	FOREIGN KEY(id_marca) REFERENCES [MARCA] (id_marca)
)
GO

CREATE TABLE [PRODUCTO] (
	id_producto INTEGER NOT NULL IDENTITY, 
	id_submarca INTEGER NOT NULL, 
	producto NVARCHAR(200) NOT NULL, 
	fecha_alta DATETIME2 NOT NULL DEFAULT CURRENT_TIMESTAMP, 
	PRIMARY KEY (id_producto), 
	CONSTRAINT uq_producto UNIQUE (id_submarca, producto), 
	FOREIGN KEY(id_submarca) REFERENCES [SUBMARCA] (id_submarca)
)
GO

CREATE TABLE [DICCIONARIO_CATALOGADO] (
	id_catalogado INTEGER NOT NULL IDENTITY, 
	id_cliente SMALLINT NOT NULL, 
	llave NVARCHAR(700) NOT NULL, 
	id_categoria INTEGER NULL, 
	id_marca INTEGER NULL, 
	id_submarca INTEGER NULL, 
	id_producto INTEGER NULL, 
	categoria_origen NVARCHAR(200) NULL, 
	marca_origen NVARCHAR(255) NULL, 
	submarca_origen NVARCHAR(200) NULL, 
	producto_origen NVARCHAR(250) NULL, 
	grupo_cliente NVARCHAR(120) NULL, 
	categoria_cliente NVARCHAR(200) NULL, 
	marca_cliente NVARCHAR(200) NULL, 
	es_excluido BIT NOT NULL, 
	fecha_carga DATETIME2 NOT NULL DEFAULT CURRENT_TIMESTAMP, 
	PRIMARY KEY (id_catalogado), 
	CONSTRAINT uq_catalogado_llave UNIQUE (id_cliente, llave), 
	FOREIGN KEY(id_cliente) REFERENCES [CLIENTE] (id_cliente), 
	FOREIGN KEY(id_categoria) REFERENCES [CATEGORIA] (id_categoria), 
	FOREIGN KEY(id_marca) REFERENCES [MARCA] (id_marca), 
	FOREIGN KEY(id_submarca) REFERENCES [SUBMARCA] (id_submarca), 
	FOREIGN KEY(id_producto) REFERENCES [PRODUCTO] (id_producto)
)
GO

CREATE TABLE [DICCIONARIO_EXTENDIDO] (
	id_extendido INTEGER NOT NULL IDENTITY, 
	id_cliente SMALLINT NOT NULL, 
	llave NVARCHAR(700) NOT NULL, 
	llave_vieja NVARCHAR(700) NULL, 
	id_categoria INTEGER NULL, 
	id_marca INTEGER NULL, 
	id_submarca INTEGER NULL, 
	id_producto INTEGER NULL, 
	categoria_origen NVARCHAR(150) NULL, 
	marca_origen NVARCHAR(150) NULL, 
	submarca_origen NVARCHAR(150) NULL, 
	producto_origen NVARCHAR(200) NULL, 
	marca_dashboard NVARCHAR(150) NULL, 
	grupo NVARCHAR(100) NULL, 
	subgrupo NVARCHAR(100) NULL, 
	competencia_de NVARCHAR(100) NULL, 
	tipo_competencia NVARCHAR(2) NULL, 
	considerar_competencia NVARCHAR(2) NULL, 
	es_excluido BIT NOT NULL, 
	fecha_carga DATETIME2 NOT NULL DEFAULT CURRENT_TIMESTAMP, 
	PRIMARY KEY (id_extendido), 
	CONSTRAINT uq_extendido_llave UNIQUE (id_cliente, llave), 
	FOREIGN KEY(id_cliente) REFERENCES [CLIENTE] (id_cliente), 
	FOREIGN KEY(id_categoria) REFERENCES [CATEGORIA] (id_categoria), 
	FOREIGN KEY(id_marca) REFERENCES [MARCA] (id_marca), 
	FOREIGN KEY(id_submarca) REFERENCES [SUBMARCA] (id_submarca), 
	FOREIGN KEY(id_producto) REFERENCES [PRODUCTO] (id_producto)
)
GO

CREATE TABLE [DICCIONARIO] (
	id_diccionario INTEGER NOT NULL IDENTITY, 
	id_cliente SMALLINT NOT NULL, 
	id_categoria INTEGER NOT NULL, 
	id_marca INTEGER NOT NULL, 
	id_submarca INTEGER NOT NULL, 
	id_producto INTEGER NOT NULL, 
	id_catalogado INTEGER NULL, 
	id_extendido INTEGER NULL, 
	match_categoria_marca VARCHAR(20) NOT NULL, 
	fecha_alta DATETIME2 NOT NULL DEFAULT CURRENT_TIMESTAMP, 
	fecha_actualizacion DATETIME2 NULL, 
	PRIMARY KEY (id_diccionario), 
	CONSTRAINT uq_diccionario_combo UNIQUE (id_cliente, id_categoria, id_producto), 
	FOREIGN KEY(id_cliente) REFERENCES [CLIENTE] (id_cliente), 
	FOREIGN KEY(id_categoria) REFERENCES [CATEGORIA] (id_categoria), 
	FOREIGN KEY(id_marca) REFERENCES [MARCA] (id_marca), 
	FOREIGN KEY(id_submarca) REFERENCES [SUBMARCA] (id_submarca), 
	FOREIGN KEY(id_producto) REFERENCES [PRODUCTO] (id_producto), 
	FOREIGN KEY(id_catalogado) REFERENCES [DICCIONARIO_CATALOGADO] (id_catalogado), 
	FOREIGN KEY(id_extendido) REFERENCES [DICCIONARIO_EXTENDIDO] (id_extendido)
)
GO

CREATE TABLE [DIGITAL] (
	id_digital INTEGER NOT NULL IDENTITY, 
	id_cliente SMALLINT NOT NULL, 
	id_periodo INTEGER NOT NULL, 
	id_diccionario INTEGER NOT NULL, 
	id_archivo INTEGER NOT NULL, 
	fila_origen INTEGER NOT NULL, 
	fecha DATE NOT NULL, 
	canal NVARCHAR(200) NOT NULL, 
	sitio_web NVARCHAR(200) NULL, 
	editor NVARCHAR(200) NULL, 
	id_tipo_spot SMALLINT NULL, 
	dispositivo NVARCHAR(60) NULL, 
	pais NVARCHAR(100) NULL, 
	campana NVARCHAR(500) NULL, 
	version_texto NVARCHAR(1000) NULL, 
	impacto BIGINT NULL, 
	inserciones BIGINT NULL, 
	inversion NUMERIC(19, 4) NOT NULL, 
	valorizacion_usd NUMERIC(19, 6) NULL, 
	fecha_insercion DATETIME2 NOT NULL DEFAULT CURRENT_TIMESTAMP, 
	PRIMARY KEY (id_digital), 
	CONSTRAINT uq_digital_origen UNIQUE (id_archivo, fila_origen), 
	FOREIGN KEY(id_cliente) REFERENCES [CLIENTE] (id_cliente), 
	FOREIGN KEY(id_periodo) REFERENCES [PERIODO] (id_periodo), 
	FOREIGN KEY(id_diccionario) REFERENCES [DICCIONARIO] (id_diccionario), 
	FOREIGN KEY(id_archivo) REFERENCES [ARCHIVO] (id_archivo), 
	FOREIGN KEY(id_tipo_spot) REFERENCES [TIPO_SPOT] (id_tipo_spot)
)
GO

CREATE INDEX ix_digital_cliente_periodo ON [DIGITAL] (id_cliente, id_periodo)
GO

CREATE TABLE [IMPRESO] (
	id_impreso INTEGER NOT NULL IDENTITY, 
	id_cliente SMALLINT NOT NULL, 
	id_periodo INTEGER NOT NULL, 
	id_diccionario INTEGER NOT NULL, 
	id_archivo INTEGER NOT NULL, 
	fila_origen INTEGER NOT NULL, 
	fecha DATE NOT NULL, 
	publicacion NVARCHAR(150) NOT NULL, 
	medio_impreso NVARCHAR(30) NULL, 
	id_tipo_spot SMALLINT NULL, 
	inversion NUMERIC(19, 4) NOT NULL, 
	fecha_insercion DATETIME2 NOT NULL DEFAULT CURRENT_TIMESTAMP, 
	PRIMARY KEY (id_impreso), 
	CONSTRAINT uq_impreso_origen UNIQUE (id_archivo, fila_origen), 
	FOREIGN KEY(id_cliente) REFERENCES [CLIENTE] (id_cliente), 
	FOREIGN KEY(id_periodo) REFERENCES [PERIODO] (id_periodo), 
	FOREIGN KEY(id_diccionario) REFERENCES [DICCIONARIO] (id_diccionario), 
	FOREIGN KEY(id_archivo) REFERENCES [ARCHIVO] (id_archivo), 
	FOREIGN KEY(id_tipo_spot) REFERENCES [TIPO_SPOT] (id_tipo_spot)
)
GO

CREATE INDEX ix_impreso_cliente_periodo ON [IMPRESO] (id_cliente, id_periodo)
GO

CREATE TABLE [RADIO] (
	id_radio INTEGER NOT NULL IDENTITY, 
	id_cliente SMALLINT NOT NULL, 
	id_periodo INTEGER NOT NULL, 
	id_diccionario INTEGER NOT NULL, 
	id_archivo INTEGER NOT NULL, 
	fila_origen INTEGER NOT NULL, 
	fecha DATE NOT NULL, 
	id_estacion SMALLINT NOT NULL, 
	id_tipo_spot SMALLINT NULL, 
	id_version INTEGER NULL, 
	campana NVARCHAR(300) NULL, 
	cobertura NVARCHAR(60) NULL, 
	inserciones INTEGER NOT NULL, 
	duracion_seg SMALLINT NULL, 
	duracion_total INTEGER NULL, 
	tarifa NUMERIC(19, 4) NULL, 
	inversion NUMERIC(19, 4) NOT NULL, 
	fecha_insercion DATETIME2 NOT NULL DEFAULT CURRENT_TIMESTAMP, 
	PRIMARY KEY (id_radio), 
	CONSTRAINT uq_radio_origen UNIQUE (id_archivo, fila_origen), 
	FOREIGN KEY(id_cliente) REFERENCES [CLIENTE] (id_cliente), 
	FOREIGN KEY(id_periodo) REFERENCES [PERIODO] (id_periodo), 
	FOREIGN KEY(id_diccionario) REFERENCES [DICCIONARIO] (id_diccionario), 
	FOREIGN KEY(id_archivo) REFERENCES [ARCHIVO] (id_archivo), 
	FOREIGN KEY(id_estacion) REFERENCES [RADIO_ESTACION] (id_estacion), 
	FOREIGN KEY(id_tipo_spot) REFERENCES [TIPO_SPOT] (id_tipo_spot), 
	FOREIGN KEY(id_version) REFERENCES [VERSION] (id_version)
)
GO

CREATE INDEX ix_radio_cliente_periodo ON [RADIO] (id_cliente, id_periodo)
GO

CREATE TABLE [TV_SPOT] (
	id_tv_spot INTEGER NOT NULL IDENTITY, 
	id_cliente SMALLINT NOT NULL, 
	id_periodo INTEGER NOT NULL, 
	id_diccionario INTEGER NOT NULL, 
	id_archivo INTEGER NOT NULL, 
	fila_origen INTEGER NOT NULL, 
	fecha DATE NOT NULL, 
	id_canal SMALLINT NOT NULL, 
	id_programa INTEGER NULL, 
	id_tipo_spot SMALLINT NULL, 
	id_version INTEGER NULL, 
	duracion_seg SMALLINT NULL, 
	inserciones INTEGER NOT NULL, 
	inversion NUMERIC(19, 4) NOT NULL, 
	fecha_insercion DATETIME2 NOT NULL DEFAULT CURRENT_TIMESTAMP, 
	PRIMARY KEY (id_tv_spot), 
	CONSTRAINT uq_tv_spot_origen UNIQUE (id_archivo, fila_origen), 
	FOREIGN KEY(id_cliente) REFERENCES [CLIENTE] (id_cliente), 
	FOREIGN KEY(id_periodo) REFERENCES [PERIODO] (id_periodo), 
	FOREIGN KEY(id_diccionario) REFERENCES [DICCIONARIO] (id_diccionario), 
	FOREIGN KEY(id_archivo) REFERENCES [ARCHIVO] (id_archivo), 
	FOREIGN KEY(id_canal) REFERENCES [TV_CANAL] (id_canal), 
	FOREIGN KEY(id_programa) REFERENCES [TV_PROGRAMA] (id_programa), 
	FOREIGN KEY(id_tipo_spot) REFERENCES [TIPO_SPOT] (id_tipo_spot), 
	FOREIGN KEY(id_version) REFERENCES [VERSION] (id_version)
)
GO

CREATE INDEX ix_tv_spot_cliente_periodo ON [TV_SPOT] (id_cliente, id_periodo)
GO

CREATE TABLE [TV_RATING] (
	id_tv_rating BIGINT NOT NULL IDENTITY, 
	id_tv_spot INTEGER NOT NULL, 
	id_target SMALLINT NOT NULL, 
	id_archivo INTEGER NOT NULL, 
	rating_pct NUMERIC(9, 2) NULL, 
	rating_miles NUMERIC(12, 2) NULL, 
	PRIMARY KEY (id_tv_rating), 
	CONSTRAINT uq_tv_rating UNIQUE (id_tv_spot, id_target), 
	FOREIGN KEY(id_tv_spot) REFERENCES [TV_SPOT] (id_tv_spot), 
	FOREIGN KEY(id_target) REFERENCES [TV_TARGET] (id_target), 
	FOREIGN KEY(id_archivo) REFERENCES [ARCHIVO] (id_archivo)
)
GO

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
GO

CREATE VIEW vw_tv AS
SELECT 
    cl.id_cliente, cl.nombre_cliente AS cliente,
    pe.id_periodo, pe.year, pe.month, pe.month_name,
    f.fecha,
    dv.categoria, dv.sector, dv.marca, dv.compania, dv.submarca, dv.producto,
    dv.grupo_cliente, dv.categoria_cliente, dv.marca_cliente,

    'TV' AS medio,
    can.canal AS vehiculo,
    f.id_tv_spot, can.tipo_tv, can.televisora, pr.programa,
    ts.tipo_spot, v.version, f.duracion_seg,
    f.inserciones, f.inversion
FROM TV_SPOT f

JOIN CLIENTE cl ON cl.id_cliente = f.id_cliente
JOIN PERIODO pe ON pe.id_periodo = f.id_periodo
JOIN vw_diccionario_visible dv ON dv.id_diccionario = f.id_diccionario AND dv.es_visible = 1

JOIN TV_CANAL can        ON can.id_canal   = f.id_canal
LEFT JOIN TV_PROGRAMA pr ON pr.id_programa = f.id_programa
LEFT JOIN TIPO_SPOT ts   ON ts.id_tipo_spot = f.id_tipo_spot
LEFT JOIN VERSION v      ON v.id_version   = f.id_version
GO

CREATE VIEW vw_radio AS
SELECT 
    cl.id_cliente, cl.nombre_cliente AS cliente,
    pe.id_periodo, pe.year, pe.month, pe.month_name,
    f.fecha,
    dv.categoria, dv.sector, dv.marca, dv.compania, dv.submarca, dv.producto,
    dv.grupo_cliente, dv.categoria_cliente, dv.marca_cliente,

    'RADIO' AS medio,
    es.estacion AS vehiculo,
    es.localidad, f.campana, f.cobertura,
    ts.tipo_spot, v.version, f.duracion_seg, f.duracion_total, f.tarifa,
    f.inserciones, f.inversion
FROM RADIO f

JOIN CLIENTE cl ON cl.id_cliente = f.id_cliente
JOIN PERIODO pe ON pe.id_periodo = f.id_periodo
JOIN vw_diccionario_visible dv ON dv.id_diccionario = f.id_diccionario AND dv.es_visible = 1

JOIN RADIO_ESTACION es ON es.id_estacion = f.id_estacion
LEFT JOIN TIPO_SPOT ts ON ts.id_tipo_spot = f.id_tipo_spot
LEFT JOIN VERSION v    ON v.id_version   = f.id_version
GO

CREATE VIEW vw_impreso AS
SELECT 
    cl.id_cliente, cl.nombre_cliente AS cliente,
    pe.id_periodo, pe.year, pe.month, pe.month_name,
    f.fecha,
    dv.categoria, dv.sector, dv.marca, dv.compania, dv.submarca, dv.producto,
    dv.grupo_cliente, dv.categoria_cliente, dv.marca_cliente,

    'IMPRESO' AS medio,
    f.publicacion AS vehiculo,
    f.medio_impreso, ts.tipo_spot,
    1 AS inserciones, f.inversion
FROM IMPRESO f

JOIN CLIENTE cl ON cl.id_cliente = f.id_cliente
JOIN PERIODO pe ON pe.id_periodo = f.id_periodo
JOIN vw_diccionario_visible dv ON dv.id_diccionario = f.id_diccionario AND dv.es_visible = 1

LEFT JOIN TIPO_SPOT ts ON ts.id_tipo_spot = f.id_tipo_spot
GO

CREATE VIEW vw_digital AS
SELECT 
    cl.id_cliente, cl.nombre_cliente AS cliente,
    pe.id_periodo, pe.year, pe.month, pe.month_name,
    f.fecha,
    dv.categoria, dv.sector, dv.marca, dv.compania, dv.submarca, dv.producto,
    dv.grupo_cliente, dv.categoria_cliente, dv.marca_cliente,

    'DIGITAL' AS medio,
    f.canal AS vehiculo,
    f.sitio_web, f.editor, ts.tipo_spot, f.dispositivo, f.pais, f.campana,
    f.version_texto, f.impacto, f.valorizacion_usd,
    f.inserciones, f.inversion
FROM DIGITAL f

JOIN CLIENTE cl ON cl.id_cliente = f.id_cliente
JOIN PERIODO pe ON pe.id_periodo = f.id_periodo
JOIN vw_diccionario_visible dv ON dv.id_diccionario = f.id_diccionario AND dv.es_visible = 1

LEFT JOIN TIPO_SPOT ts ON ts.id_tipo_spot = f.id_tipo_spot
GO

CREATE VIEW vw_base_universal AS
SELECT 
    id_cliente, cliente, id_periodo, year, month, month_name, fecha,
    categoria, sector, marca, compania, submarca, producto,
    grupo_cliente, categoria_cliente, marca_cliente,
    medio, vehiculo, inserciones, inversion
 FROM vw_tv
UNION ALL SELECT 
    id_cliente, cliente, id_periodo, year, month, month_name, fecha,
    categoria, sector, marca, compania, submarca, producto,
    grupo_cliente, categoria_cliente, marca_cliente,
    medio, vehiculo, inserciones, inversion
 FROM vw_radio
UNION ALL SELECT 
    id_cliente, cliente, id_periodo, year, month, month_name, fecha,
    categoria, sector, marca, compania, submarca, producto,
    grupo_cliente, categoria_cliente, marca_cliente,
    medio, vehiculo, inserciones, inversion
 FROM vw_impreso
UNION ALL SELECT 
    id_cliente, cliente, id_periodo, year, month, month_name, fecha,
    categoria, sector, marca, compania, submarca, producto,
    grupo_cliente, categoria_cliente, marca_cliente,
    medio, vehiculo, inserciones, inversion
 FROM vw_digital
GO

CREATE VIEW vw_tv_targets AS
SELECT
    t.id_cliente, t.cliente, t.id_periodo, t.year, t.month, t.fecha,
    t.marca_cliente, t.producto, t.vehiculo AS canal, t.programa,
    t.id_tv_spot, tg.target, r.rating_pct, r.rating_miles,
    t.inserciones, t.inversion
FROM vw_tv t
JOIN TV_RATING r  ON r.id_tv_spot = t.id_tv_spot
JOIN TV_TARGET tg ON tg.id_target = r.id_target
GO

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
GO

