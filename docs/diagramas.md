# Diagramas

GitHub dibuja estos bloques automáticamente.

## Modelo entidad-relación (22 tablas)

```mermaid
erDiagram
    CLIENTE ||--o{ ARCHIVO : recibe
    PERIODO ||--o{ ARCHIVO : "del mes"
    MEDIO   ||--o{ ARCHIVO : "de medio"

    CATEGORIA ||--o{ DICCIONARIO : clasifica
    MARCA     ||--o{ SUBMARCA : tiene
    SUBMARCA  ||--o{ PRODUCTO : tiene
    PRODUCTO  ||--o{ DICCIONARIO : combina
    CLIENTE   ||--o{ DICCIONARIO : ve
    CLIENTE   ||--o{ DICCIONARIO_CATALOGADO : "catalogo estandar"
    CLIENTE   ||--o{ DICCIONARIO_EXTENDIDO : "catalogo excepcion"
    DICCIONARIO_CATALOGADO |o--o{ DICCIONARIO : empata
    DICCIONARIO_EXTENDIDO  |o--o{ DICCIONARIO : empata

    DICCIONARIO ||--o{ TV_SPOT : producto
    DICCIONARIO ||--o{ RADIO : producto
    DICCIONARIO ||--o{ IMPRESO : producto
    DICCIONARIO ||--o{ DIGITAL : producto
    ARCHIVO ||--o{ TV_SPOT : origen
    ARCHIVO ||--o{ RADIO : origen
    ARCHIVO ||--o{ IMPRESO : origen
    ARCHIVO ||--o{ DIGITAL : origen

    TV_CANAL    ||--o{ TV_SPOT : canal
    TV_PROGRAMA |o--o{ TV_SPOT : programa
    TIPO_SPOT   |o--o{ TV_SPOT : tipo
    VERSION     |o--o{ TV_SPOT : version
    TV_SPOT     ||--o{ TV_RATING : ratings
    TV_TARGET   ||--o{ TV_RATING : target
    RADIO_ESTACION ||--o{ RADIO : estacion
    TIPO_SPOT   |o--o{ RADIO : tipo
    VERSION     |o--o{ RADIO : version
    TIPO_SPOT   |o--o{ IMPRESO : tipo
    TIPO_SPOT   |o--o{ DIGITAL : tipo

    CLIENTE {
        smallint id_cliente PK
        varchar codigo UK
        nvarchar nombre_cliente
        bit usa_diccionario_extendido
        bit activo
    }
    MEDIO {
        tinyint id_medio PK
        varchar codigo UK
        nvarchar medio
    }
    PERIODO {
        int id_periodo PK "YYYYMM"
        smallint year
        smallint month
        nvarchar month_name
        date fecha_inicio
        date fecha_fin
    }
    ARCHIVO {
        int id_archivo PK
        smallint id_cliente FK
        int id_periodo FK
        tinyint id_medio FK
        nvarchar nombre_archivo
        char hash_archivo "SHA-256"
        int filas_leidas
        int filas_cargadas
        int filas_rechazadas
        int filas_duplicadas
        int filas_excluidas
        varchar estado "CARGADO o ERROR"
    }
    CATEGORIA {
        int id_categoria PK
        nvarchar categoria UK
        nvarchar sector
    }
    MARCA {
        int id_marca PK
        nvarchar marca UK
        nvarchar compania
    }
    SUBMARCA {
        int id_submarca PK
        int id_marca FK
        nvarchar submarca
    }
    PRODUCTO {
        int id_producto PK
        int id_submarca FK
        nvarchar producto
    }
    DICCIONARIO {
        int id_diccionario PK
        smallint id_cliente FK
        int id_categoria FK
        int id_marca FK
        int id_submarca FK
        int id_producto FK
        int id_catalogado FK
        int id_extendido FK
        varchar match_categoria_marca
    }
    DICCIONARIO_CATALOGADO {
        int id_catalogado PK
        smallint id_cliente FK
        nvarchar llave "CAT|MARCA|SUB|PROD"
        nvarchar grupo_cliente
        nvarchar marca_cliente
        bit es_excluido
    }
    DICCIONARIO_EXTENDIDO {
        int id_extendido PK
        smallint id_cliente FK
        nvarchar llave
        nvarchar marca_dashboard
        nvarchar grupo
        nvarchar subgrupo
        nvarchar competencia_de
        bit es_excluido
    }
    TV_SPOT {
        int id_tv_spot PK
        int id_diccionario FK
        int id_archivo FK
        int fila_origen
        date fecha
        smallint id_canal FK
        int id_programa FK
        decimal inversion
    }
    TV_RATING {
        bigint id_tv_rating PK
        int id_tv_spot FK
        smallint id_target FK
        decimal rating_pct
        decimal rating_miles
    }
    RADIO {
        int id_radio PK
        int id_diccionario FK
        int id_archivo FK
        int fila_origen
        smallint id_estacion FK
        decimal inversion
    }
    IMPRESO {
        int id_impreso PK
        int id_diccionario FK
        int id_archivo FK
        int fila_origen
        nvarchar publicacion
        decimal inversion
    }
    DIGITAL {
        int id_digital PK
        int id_diccionario FK
        int id_archivo FK
        int fila_origen
        nvarchar canal
        bigint impacto
        decimal inversion
    }
    TV_CANAL {
        smallint id_canal PK
        nvarchar canal UK
    }
    TV_PROGRAMA {
        int id_programa PK
        nvarchar programa UK
    }
    TV_TARGET {
        smallint id_target PK
        nvarchar target UK
    }
    TIPO_SPOT {
        smallint id_tipo_spot PK
        nvarchar tipo_spot UK
    }
    VERSION {
        int id_version PK
        nvarchar version UK
    }
    RADIO_ESTACION {
        smallint id_estacion PK
        nvarchar estacion
        nvarchar localidad
    }
```

## Flujo de la carga

```mermaid
flowchart TD
    A["CLI<br/>python -m etl cargar --cliente X --medio tv --year 2026 --month 8"] --> B["Leer config JSON<br/>settings + medios + cliente<br/>contraseña desde .env"]
    B --> C["Resolver periodos<br/>month / year / ambos / rango"]
    C --> D{"Revisión previa:<br/>¿dos Excel con el mismo prefijo MM_?"}
    D -- sí --> X1["ABORTA todo<br/>(no se carga nada)"]
    D -- no --> E["Por cada cliente × medio × mes"]
    E --> F{"¿Existe Excel<br/>MM_*.xlsx?"}
    F -- no --> S1["SIN_ARCHIVO"]
    F -- sí --> G["SHA-256 del archivo"]
    G --> H{"¿Ese hash ya está<br/>CARGADO en ARCHIVO?"}
    H -- sí --> S2["OMITIDO<br/>(no toca la base)"]
    H -- no --> I["Leer Excel con pandas<br/>mapear encabezados<br/>normalizar texto"]
    I --> J["Validar filas<br/>fecha fuera del mes · totales · vacíos · inversión no numérica"]
    J -->|rechazadas| R["CSV de rechazos<br/>con fila_origen y motivo"]
    J -->|válidas| T0
    subgraph TX["Una transacción por mes"]
        T0["Registrar ARCHIVO (CARGANDO)"] --> T1["Quitar filas cuya fila_origen<br/>ya está cargada para ese cliente/medio/mes"]
        T1 --> T2["Alta de dimensiones faltantes<br/>reutiliza ids existentes<br/>categoría → marca → submarca → producto"]
        T2 --> T3["Resolver DICCIONARIO<br/>llave CAT|MARCA|SUB|PROD vs catálogo del cliente<br/>COMPLETO → SUBMARCA → CATEGORIA_MARCA → SIN_MATCH"]
        T3 --> T4["Dimensiones del medio<br/>canal, programa, estación, versión, tipo de spot"]
        T4 --> T5["INSERT masivo en hechos<br/>TV_SPOT (+TV_RATING) / RADIO / IMPRESO / DIGITAL"]
        T5 --> T6{"Validación<br/>filas y Σ inversión en base<br/>== lo leído del Excel"}
    end
    T6 -- cuadra --> OK["COMMIT<br/>ARCHIVO = CARGADO con conteos<br/>reporte de marcas/categorías nuevas"]
    T6 -- no cuadra --> RB["ROLLBACK<br/>ARCHIVO = ERROR con mensaje"]
    OK --> V["Vistas por cliente filtran por ids<br/>vw_diccionario_visible → vw_tv, vw_radio,<br/>vw_impreso, vw_digital, vw_base_universal"]
```
