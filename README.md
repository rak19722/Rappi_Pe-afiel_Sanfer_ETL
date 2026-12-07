# media-spend-etl

Pipeline ETL de monitoreo publicitario: Excel mensual → SQL Server en 3FN.

Pipeline en Python que carga cada mes los reportes de inversión publicitaria (TV, radio,
impresos y digital) que llegan en Excel, los normaliza y los guarda en un modelo relacional
en tercera forma normal sobre SQL Server / Azure SQL. Cada cliente ve, en sus vistas, solo
las marcas y productos que su catálogo permite.

> **Contexto.** Esta es una reconstrucción para portafolio de un proyecto real que hice en
> sep–oct 2026. El código original quedó en la empresa; aquí rehíce el diseño completo con
> **clientes, marcas y datos ficticios** (generados por un script). En el proyecto real la base
> pasó de **~25 GB a ~4 GB** con **~60 millones de filas** al normalizar las tablas planas
> (una por medio y por cliente) a este modelo.

## Qué resuelve

| Problema original | Cómo lo resuelve el pipeline |
|---|---|
| Una tabla plana por cliente y por medio, con textos repetidos millones de veces | Modelo 3FN de 22 tablas: los textos viven una vez en dimensiones y los hechos guardan ids |
| Carga manual de Excel desde SharePoint cada mes | CLI que busca el Excel del mes por prefijo (`08_...xlsx`) y lo carga solo |
| Duplicados al volver a subir el mismo archivo | Identidad del archivo por **SHA-256**; si ya se cargó, se omite |
| El proveedor agrega filas al Excel del mes y lo vuelve a mandar | Solo se insertan las filas cuya `fila_origen` aún no existe para ese cliente/medio/mes |
| Filas basura: totales, encabezados repetidos, fechas de otro mes | Validación por fila; las rechazadas van a un CSV con el motivo |
| "Pepsi", "PEPSÍ ", "pepsi" como tres marcas distintas | Normalización (mayúsculas, sin acentos, espacios) y reutilización de ids existentes |
| Cada cliente solo debe ver ciertas combinaciones (p. ej. solo bebidas no alcohólicas) | Diccionario de filtros por llave concatenada, resuelto a ids una vez y usado por las vistas |
| Cargas a medias si algo falla | Una transacción por mes con validación de conteos y suma de inversión; si no cuadra, `ROLLBACK` |

## Inicio rápido (demo local con SQLite)

```bash
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt

python scripts/generar_datos_ejemplo.py                # 30 Excel de ejemplo (jul–sep 2026) + catálogos
python -m etl init                                     # crea 22 tablas + vistas en data/demo.db

python -m etl catalogo --cliente bebidas_aurora     --archivo data/catalogos/bebidas_aurora.xlsx
python -m etl catalogo --cliente botanas_norte      --archivo data/catalogos/botanas_norte.xlsx
python -m etl catalogo --cliente laboratorios_delta --archivo data/catalogos/laboratorios_delta.xlsx

python -m etl analizar --todos                         # revisa los Excel sin tocar la base
python -m etl cargar --todos --from 2026-07 --to 2026-09
python -m etl cargar --todos --from 2026-07 --to 2026-09   # 2a vez: todo sale OMITIDO
python -m etl verificar --cliente bebidas_aurora --year 2026 --month 8   # Excel vs base
python -m etl historico --todos                        # tabla de control de todos los meses
python -m etl sin-catalogar --cliente bebidas_aurora   # marcas que el catálogo aún no cubre

pytest -q                                              # 30 pruebas
```

Salida de la carga (recortada):

```
OK bebidas_aurora  tv  2026-07  CARGADO  cargadas=200 rechazadas=4 duplicadas=0 ocultas_por_diccionario=57 inversion=$46,003,181.19
      nuevas en MARCA (5): MONTAÑA, BURBUJA COLA, CHISPA COLA, VALLE SOL, FRESQUITA
      nuevas en DICCIONARIO (7): CERVEZAS|MONTAÑA|MONTAÑA OSCURA|MONTAÑA OSCURA 355ML -> CATEGORIA_MARCA, ...
OK bebidas_aurora  tv  2026-09  CARGADO  cargadas=200 rechazadas=4 duplicadas=0 ocultas_por_diccionario=78 inversion=$49,848,105.01
      nuevas en MARCA (1): KOLA REAL
      nuevas en DICCIONARIO (1): REFRESCOS|KOLA REAL|KOLA REAL|KOLA REAL -> SIN_MATCH
...
Resumen: 30 meses revisados, 6000 filas cargadas, 0 con error.
```

## Uso contra SQL Server / Azure SQL

1. Instala el [ODBC Driver 18 for SQL Server](https://learn.microsoft.com/sql/connect/odbc/download-odbc-driver-for-sql-server).
2. Copia `.env.example` a `.env` y pon tu cadena de conexión en `ETL_DB_URL`
   (la contraseña vive solo en `.env`, que está en `.gitignore`; nunca en los JSON).
3. `python -m etl init` crea tablas y vistas. Si prefieres revisarlas antes, el DDL está en
   [`sql/schema.sql`](sql/schema.sql) (se regenera con `python -m etl ddl --dialecto mssql > sql/schema.sql`).

Con SQL Server el engine se crea con `fast_executemany=True` para que los `INSERT` masivos de
pyodbc vayan por lotes.

## CLI

| Comando | Qué hace | ¿Escribe en la base? |
|---|---|---|
| `init` | crea tablas y vistas, sincroniza clientes y medios | sí |
| `catalogo` | carga el catálogo de filtros de un cliente | sí |
| `analizar` | revisa los Excel y genera un reporte en Excel | **no** |
| `cargar` | carga los meses indicados | sí |
| `verificar` | compara Excel vs base, mes por mes | **no** |
| `historico` | tabla de control de todos los meses (CSV + Markdown) | **no** |
| `sin-catalogar` | combinaciones que el catálogo del cliente aún no cubre | no |
| `ddl` | imprime el DDL para SQL Server, SQLite o PostgreSQL | no |

`analizar`, `cargar` y `verificar` comparten los mismos argumentos:

```
(--cliente CODIGO | --todos) [--medio tv|radio|impreso|digital|todos]
[--year YYYY] [--month M] [--from YYYY-MM --to YYYY-MM]
```

En `analizar` y `verificar` los periodos son opcionales: sin ellos se revisan todos los meses
que tengan Excel. `cargar` además acepta `--reemplazar`.

| Argumentos | Periodos que carga |
|---|---|
| `--year 2026 --month 8` | agosto 2026 |
| `--month 8` | agosto del año en curso |
| `--year 2026` | todo 2026 (hasta el mes actual si es el año en curso) |
| `--from 2026-06 --to 2026-09` | junio a septiembre |

Códigos de salida: `0` todo bien · `1` algún mes terminó en ERROR (o, en `verificar`/`historico`,
algún mes no cuadra) · `2` error de uso/config · `3` abortado por dos Excel del mismo mes.

### Qué hacer cada mes

1. Copiar los Excel nuevos a `data/entrada/<cliente>/<medio>/<YYYY>/<MM>_....xlsx`.
2. `python -m etl analizar --todos --year 2026 --month 9` y revisar las hojas
   `inconsistencias` y `repetidas` del reporte.
3. `python -m etl cargar --todos --year 2026 --month 9`.
4. `python -m etl verificar --todos --year 2026 --month 9`: cada mes debe decir `cuadra`.
5. De vez en cuando, o antes de una presentación: `python -m etl historico --todos`.

### Reportes

Todo lo que generan los comandos queda en `data/reportes/<cliente>/` (ignorado por git):

| Carpeta | Lo genera | Contenido |
|---|---|---|
| `analisis/` | `analizar` | Excel con hojas `resumen`, `encabezados`, `inconsistencias`, `repetidas`, `marcas`, `categorias`, `submarcas`, `productos` |
| `rechazadas/` | `cargar` | CSV con cada fila rechazada, su `fila_origen` y el motivo |
| `verificacion/` | `verificar` | CSV con las filas que faltan o sobran cuando un mes no cuadra |
| `historico/` | `historico` | tabla de control en CSV y Markdown (lista para pegar en un correo) |

`verificar` compara en tres niveles: conteo de filas, suma de inversión y **fila por fila**.
Como estos datos no traen una llave única (dos spots idénticos el mismo día pueden ser
legítimos), la comparación fila por fila usa la "huella" de cada registro (fecha, producto,
vehículo, inversión) como multiconjunto: si el Excel la trae 3 veces y la base 2, falta una.
Estados posibles: `cuadra`, `incompleto`, `de más`, `NO cuadra`, `sin cargar`, `sin Excel`,
`error Excel`.

## Configuración (JSON)

```
config/
├── config.json              rutas, variable con la conexión y columnas del Excel por medio
└── clientes/
    ├── bebidas_aurora.json
    ├── botanas_norte.json
    └── laboratorios_delta.json
```

```json
{
  "id_cliente": 1,
  "codigo": "bebidas_aurora",
  "nombre": "Bebidas Aurora",
  "activo": true,
  "medios": ["tv", "radio", "impreso", "digital"],
  "diccionario": "estandar"
}
```

Agregar un cliente nuevo = agregar un JSON y su carpeta de entrada. Si el proveedor cambia
el nombre de una columna, se cambia en `config.json` sin tocar código.

### Carpeta de entrada

```
data/entrada/<codigo_cliente>/<medio>/<YYYY>/<MM>_<lo-que-sea>.xlsx
data/entrada/bebidas_aurora/tv/2026/08_tv.xlsx
```

En producción esta carpeta era la biblioteca de SharePoint sincronizada con OneDrive.

## Modelo de datos

22 tablas en 3FN + 8 vistas. Diagrama completo en [`docs/diagramas.md`](docs/diagramas.md).

| Grupo | Tablas |
|---|---|
| Catálogos generales | `CLIENTE`, `MEDIO`, `PERIODO` |
| Jerarquía de producto | `CATEGORIA`, `MARCA` → `SUBMARCA` → `PRODUCTO` |
| Diccionario de filtros | `DICCIONARIO`, `DICCIONARIO_CATALOGADO`, `DICCIONARIO_EXTENDIDO` |
| Control de carga | `ARCHIVO` (hash, conteos, estado, error) |
| Dimensiones por medio | `TV_CANAL`, `TV_PROGRAMA`, `TV_TARGET`, `TIPO_SPOT`, `VERSION`, `RADIO_ESTACION` |
| Hechos | `TV_SPOT` (+ `TV_RATING`), `RADIO`, `IMPRESO`, `DIGITAL` |

Vistas: `vw_diccionario_visible` (auxiliar), `vw_tv`, `vw_radio`, `vw_impreso`, `vw_digital`,
`vw_base_universal` (los 4 medios con columnas comunes), `vw_tv_targets` (spot × target) y
`vw_tv_unificada` (un spot por fila con los ratings principales en columnas).

### Cómo funciona el diccionario de filtros

Cada cliente entrega un catálogo (Excel) con reglas por combinación de
**categoría + marca + submarca + producto**. Las partes vacías son comodín:

| Categoria | Marca | Submarca | Producto | GrupoCliente | Excluir |
|---|---|---|---|---|---|
| Refrescos | Burbuja Cola | | | NO ALCOHOLICAS | NO |
| Refrescos | Burbuja Cola | Burbuja Cola Cero | | NO ALCOHOLICAS | NO |
| Cervezas | Montaña | | | ALCOHOLICAS | SI |

1. Al cargar datos, cada combinación nueva se registra una vez en `DICCIONARIO` y se empata
   contra el catálogo con la llave concatenada, de lo más específico a lo más general:
   `REFRESCOS|BURBUJA COLA|BURBUJA COLA CERO|BURBUJA COLA CERO 600ML` → `...|BURBUJA COLA CERO|*` → `REFRESCOS|BURBUJA COLA|*|*`.
   El nivel que empató queda en `match_categoria_marca` (`COMPLETO`, `SUBMARCA`, `CATEGORIA_MARCA` o `SIN_MATCH`).
2. Las vistas **no comparan textos**: solo hacen `JOIN` por `id_diccionario` contra
   `vw_diccionario_visible`, que resuelve `es_visible` con ids. Por eso filtrar millones de
   filas es barato.
3. Lo que no está catalogado (`SIN_MATCH`) no se muestra y se reporta en cada carga y con
   `python -m etl sin-catalogar`, para que el analista lo agregue al catálogo.
4. Al cargar un catálogo nuevo se re-empata todo el diccionario del cliente; las vistas
   cambian al instante sin recargar hechos.

Un cliente (aquí "Laboratorios Delta") tenía reglas que no cabían en el catálogo estándar:
grupo/subgrupo propios, nombre de marca para dashboard y relaciones de competencia
(directa/indirecta, "competencia de"). Ese cliente usa `DICCIONARIO_EXTENDIDO`; se activa con
`"diccionario": "extendido"` en su JSON.

## Estructura del repositorio

```
media-spend-etl/
├── README.md
├── requirements.txt
├── .env.example          plantilla de la conexión (el .env real nunca se sube)
├── config/
│   ├── config.json
│   └── clientes/         un JSON por cliente
├── etl/                  el código (python -m etl)
├── sql/schema.sql        tablas y vistas para SQL Server
├── docs/diagramas.md     ER y flujo
├── scripts/generar_datos_ejemplo.py
├── tests/
└── data/                 ignorada por git: entrada/, reportes/, demo.db
```

Dentro de `etl/`:

```
etl/
├── cli.py            argumentos, plan de carga y revisión previa de meses duplicados
├── config.py         lectura de JSON y .env, validación de configuración
├── periodos.py       month / year / rango -> lista de periodos
├── descubrimiento.py búsqueda del Excel por prefijo MM_ y hash SHA-256
├── lectura.py        lectura con pandas, mapeo de columnas, normalización y validación por fila
├── normalize.py      normalización de texto y llaves del diccionario
├── dimensiones.py    alta de dimensiones reutilizando ids (consulta por lotes)
├── diccionario.py    empate contra el catálogo del cliente y re-catalogación
├── catalogo.py       carga del Excel de catálogo de cada cliente
├── carga.py          carga de un mes en una transacción + validación + ROLLBACK
├── analisis.py       analizar: reporte previo de los Excel (no toca la base)
├── verificacion.py   verificar e historico: Excel vs base (solo lectura)
├── db.py             engine, creación del esquema, semillas
├── schema.py         las 22 tablas (SQLAlchemy Core, portable SQL Server / SQLite)
└── views.py          las 8 vistas
```

### Qué hace cada módulo

Ordenados en el orden en que participan en una carga.

| Módulo | Responsabilidad |
|---|---|
| `__main__.py` | Punto de entrada: permite correr `python -m etl ...` y llama a `cli.main()`. |
| `cli.py` | Define los comandos (`init`, `catalogo`, `analizar`, `cargar`, `verificar`, `historico`, `sin-catalogar`, `ddl`) y sus argumentos. Arma el plan cliente × medio × mes, revisa **antes de cargar nada** que ningún mes tenga dos Excel, imprime el resultado de cada mes y devuelve el código de salida. |
| `config.py` | Lee `config/config.json` y los JSON de `config/clientes/`, valida que estén completos y toma la cadena de conexión de `.env`. También crea las carpetas de `data/reportes/<cliente>/`. |
| `periodos.py` | Convierte `--year`, `--month`, `--from` y `--to` en una lista de periodos. Cada periodo sabe su id (`YYYYMM`), su primer y último día y el prefijo de archivo que le toca (`08_`). |
| `descubrimiento.py` | Busca el Excel de cada cliente/medio/mes en `data/entrada/` por el prefijo `MM_`, aborta si hay dos para el mismo mes, lista los meses disponibles y calcula el SHA-256 de cada archivo. |
| `lectura.py` | Lee el Excel con pandas, empata los encabezados del proveedor con los campos internos, normaliza textos y números y separa las filas válidas de las rechazadas (con su motivo). En TV también convierte los ratings por target a filas. |
| `normalize.py` | Funciones puras de texto: mayúsculas, sin acentos (conserva la Ñ) y sin espacios de más. También arma la llave `CATEGORIA\|MARCA\|SUBMARCA\|PRODUCTO` con comodines `*`. |
| `dimensiones.py` | Da de alta categorías, marcas, submarcas, productos, canales, programas, estaciones, etc. **reutilizando los ids que ya existen** y registra cuáles fueron nuevas para reportarlas. |
| `diccionario.py` | Registra cada combinación de producto que aparece en los datos de un cliente y la empata contra su catálogo (`COMPLETO` → `SUBMARCA` → `CATEGORIA_MARCA` → `SIN_MATCH`). También re-empata todo cuando cambia el catálogo y lista lo que no está catalogado. |
| `catalogo.py` | Carga el Excel de catálogo de un cliente (estándar o extendido) a su tabla de diccionario: actualiza las reglas que ya existen e inserta las nuevas. |
| `carga.py` | El corazón del pipeline. Carga un mes completo en **una transacción**: registra el `ARCHIVO`, descarta las filas ya cargadas, da de alta las dimensiones, resuelve el diccionario, inserta los hechos y valida conteos y suma de inversión. Si algo no cuadra hace `ROLLBACK` y deja el error en `ARCHIVO`. También guarda el CSV de filas rechazadas e implementa `--reemplazar`. |
| `analisis.py` | Comando `analizar`. Lee los Excel **sin tocar la base** y genera un reporte en Excel con resumen, encabezados, inconsistencias, filas repetidas y catálogos de marcas, categorías, submarcas y productos. |
| `verificacion.py` | Comandos `verificar` e `historico`, ambos de **solo lectura**. Compara el Excel contra la base por conteo, suma de inversión y huella fila por fila; asigna un estado (`cuadra`, `incompleto`, `de más`…) y genera los CSV de diferencias y la tabla de control en CSV y Markdown. |
| `db.py` | Crea el engine (con `fast_executemany` en SQL Server y llaves foráneas activadas en SQLite), crea tablas y vistas y sincroniza `CLIENTE`, `MEDIO` y `PERIODO`. |
| `schema.py` | Define las 22 tablas con SQLAlchemy Core: llaves, índices y restricciones. Es la única fuente del modelo; de aquí salen la base de la demo y `sql/schema.sql`. |
| `views.py` | El SQL de las 8 vistas, escrito para que funcione igual en SQL Server y en SQLite, y la función que las vuelve a crear. |

### Datos de ejemplo

`scripts/generar_datos_ejemplo.py` es **lo único** que genera datos de ejemplo, y no forma
parte del pipeline. Crea Excel de los cuatro medios para tres clientes ficticios (con basura
puesta a propósito para probar la validación) y sus catálogos en `data/entrada/` y
`data/catalogos/`. El pipeline nunca inventa datos: solo lee lo que encuentra en
`data/entrada/`. Las pruebas usan este mismo generador, con menos filas, en una carpeta temporal.

## Pruebas

`pytest -q` corre sobre SQLite y cubre, entre otras cosas:

- carga completa y que el cliente de bebidas **nunca** vea cerveza en sus vistas;
- que la misma marca escrita de 4 formas quede como **una** sola fila en `MARCA`;
- que volver a correr el mismo archivo no inserte nada (hash);
- que si el Excel del mes crece, solo se carguen las filas nuevas;
- que `--reemplazar` sustituya el mes completo sin dejar filas viejas;
- que dos Excel del mismo mes aborten **antes** de cargar cualquier cosa;
- que si la validación no cuadra se revierta todo (hechos y dimensiones) y quede registrado el error;
- que agregar una marca al catálogo la vuelva visible sin recargar datos;
- que `analizar` no escriba nada en la base y detecte filas repetidas;
- que `verificar` distinga `cuadra`, `incompleto` y `de más`, y que `historico` genere su tabla.

## Decisiones de diseño y diferencias con la versión original

El diagrama original tenía algunos puntos ambiguos o que hoy haría distinto; esto es lo que decidí:

- `analizar`, `verificar` e `historico` vienen de los scripts de control del proceso original
  (`1_analizar`, `3_verificar`, `4_historico`), unificados en la misma CLI.
- **Config en JSON** en vez de YAML (sin dependencia extra, valida igual).
- **Fechas con nombres estándar en inglés** en todo el proyecto: `year`, `month`, `day`
  (flags `--year/--month/--from/--to`, columnas `PERIODO.year/month/month_name`, formato
  `YYYY-MM` e `id_periodo` = `YYYYMM`). El resto del dominio queda en español.
- **Nombres de columna en snake_case** (`duracion_seg` en vez de `Duration (Sec)`); los
  nombres del proveedor solo existen en `config.json`.
- La tabla de diccionario del cliente con excepciones se llamaba como el cliente; aquí es
  `DICCIONARIO_EXTENDIDO` y aplica a cualquier cliente que lo active.
- `DICCIONARIO_CATALOGADO` tiene `llave` y `es_excluido` (en el diagrama original solo la
  tabla de excepción los tenía) para que ambos catálogos funcionen igual.
- `DICCIONARIO` guarda también `id_submarca`, y su unicidad es `(cliente, categoría, producto)`.
- Se agregó `filas_duplicadas` a `ARCHIVO` para que siempre se cumpla
  `leídas = cargadas + rechazadas + duplicadas`.
- Se omitió el "archivo universo" de TV (`id_archivo_universo`, `fila_origen_universo`):
  no recuerdo con precisión cómo se usaba y no quise inventarlo.
- `vw_tv_unificada` pivotea los targets `HOGARES` y `PERSONAS 18+`; si se usan otros
  targets hay que ajustar la vista (o usar `vw_tv_targets`, que es genérica).
- Submarca vacía hereda el nombre de la marca y producto vacío hereda la submarca, para
  que la jerarquía siempre esté completa.
- "Cargar solo lo faltante" asume que el proveedor **agrega** filas al Excel del mes y no
  reordena las existentes (la identidad de una fila es `cliente + medio + mes + fila_origen`).
  Si el proveedor corrige filas ya cargadas, se recarga el mes completo con `--reemplazar`
  (borra lo de ese cliente/medio/mes y lo vuelve a cargar, todo en la misma transacción).
- Las pruebas corren en SQLite para que el repo funcione sin servidor. El DDL de SQL Server
  se genera del mismo modelo, pero esta reconstrucción **no se ha probado contra un SQL
  Server real**; las consultas evitan sintaxis exclusiva de un motor por esa razón.

## Stack

Python 3.11+ · pandas · SQLAlchemy 2 · pyodbc · SQL Server / Azure SQL · pytest · GitHub Actions
