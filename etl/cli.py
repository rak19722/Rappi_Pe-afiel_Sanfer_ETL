"""Línea de comandos.

    python -m etl init
    python -m etl analizar --cliente bebidas_aurora --medio tv --year 2026 --month 8
    python -m etl catalogo --cliente bebidas_aurora --archivo data/catalogos/bebidas_aurora.xlsx
    python -m etl cargar --cliente bebidas_aurora --medio tv --year 2026 --month 8
    python -m etl cargar --todos --medio todos --from 2026-07 --to 2026-09
    python -m etl verificar --cliente bebidas_aurora --medio tv --year 2026 --month 8
    python -m etl historico --todos
    python -m etl sin-catalogar --cliente bebidas_aurora
    python -m etl ddl --dialecto mssql > sql/schema_sqlserver.sql
"""
from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

from sqlalchemy.schema import CreateIndex, CreateTable

from etl import schema
from etl.carga import ResultadoCarga, cargar_mes
from etl.catalogo import cargar_catalogo
from etl.config import MEDIOS_VALIDOS, ConfigError, cargar_cliente, cargar_settings, listar_clientes
from etl.db import crear_engine, inicializar, sincronizar_cliente
from etl.analisis import analizar
from etl.descubrimiento import MesDuplicadoError, buscar_archivo, periodos_disponibles
from etl.diccionario import combinaciones_sin_match
from etl.periodos import resolver_periodos
from etl.verificacion import historico, verificar_mes
from etl.views import VISTAS

EXIT_OK, EXIT_ERRORES, EXIT_USO, EXIT_ABORTADO = 0, 1, 2, 3


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="python -m etl", description="ETL de monitoreo publicitario")
    p.add_argument("--raiz", default=".", help="carpeta del proyecto (donde está config/)")
    p.add_argument("--db-url", help="sobrescribe la cadena de conexión del .env")
    p.add_argument("-v", "--verbose", action="store_true")
    sub = p.add_subparsers(dest="comando", required=True)

    sub.add_parser("init", help="crea tablas y vistas y sincroniza clientes/medios")

    c = sub.add_parser("catalogo", help="carga el catálogo de filtros de un cliente")
    c.add_argument("--cliente", required=True)
    c.add_argument("--archivo", required=True)

    def seleccion(sp, periodos=True):
        quien = sp.add_mutually_exclusive_group(required=True)
        quien.add_argument("--cliente", help="código del cliente o ruta a su JSON")
        quien.add_argument("--todos", action="store_true", help="todos los clientes activos")
        sp.add_argument("--medio", default="todos", choices=[*MEDIOS_VALIDOS, "todos"])
        if periodos:
            sp.add_argument("--year", type=int)
            sp.add_argument("--month", type=int)
            sp.add_argument("--from", dest="start", help="YYYY-MM")
            sp.add_argument("--to", dest="end", help="YYYY-MM")

    a = sub.add_parser("analizar", help="revisa los Excel y genera un reporte (no toca la base); "
                                        "sin periodo analiza todos los que haya")
    seleccion(a)

    g = sub.add_parser("cargar", help="carga los Excel de uno o varios meses")
    seleccion(g)
    g.add_argument("--reemplazar", action="store_true",
                   help="borra lo ya cargado de ese cliente/medio/mes y lo vuelve a cargar desde el Excel")

    v = sub.add_parser("verificar", help="compara Excel vs base mes por mes (solo lectura); "
                                         "sin periodo revisa todos los que tengan Excel")
    seleccion(v)

    h = sub.add_parser("historico", help="tabla de control de todos los meses en CSV y Markdown (solo lectura)")
    seleccion(h, periodos=False)

    sc = sub.add_parser("sin-catalogar", help="combinaciones que el catálogo del cliente aún no cubre")
    sc.add_argument("--cliente", required=True)

    d = sub.add_parser("ddl", help="imprime el DDL (tablas + vistas) para un motor")
    d.add_argument("--dialecto", default="mssql", choices=["mssql", "sqlite", "postgresql"])
    return p


def _imprimir(r: ResultadoCarga) -> None:
    icono = {"CARGADO": "OK ", "OMITIDO": "-- ", "SIN_ARCHIVO": ".. ", "ERROR": "!! "}[r.estado]
    linea = f"{icono}{r.cliente:<20} {r.medio:<8} {r.periodo}  {r.estado:<11}"
    if r.estado == "CARGADO":
        linea += (f" cargadas={r.filas_cargadas} rechazadas={r.filas_rechazadas} "
                  f"duplicadas={r.filas_duplicadas} ocultas_por_diccionario={r.filas_excluidas} "
                  f"inversion=${r.inversion:,.2f}")
        if r.mensaje:
            linea += f" ({r.mensaje})"
    elif r.mensaje:
        linea += f" {r.mensaje}"
    print(linea)
    for tabla, valores in r.novedades.items():
        muestra = ", ".join(valores[:5]) + (" ..." if len(valores) > 5 else "")
        print(f"      nuevas en {tabla} ({len(valores)}): {muestra}")


def _ddl(dialecto: str) -> str:
    from sqlalchemy.dialects import mssql, postgresql, sqlite
    d = {"mssql": mssql.dialect(), "sqlite": sqlite.dialect(), "postgresql": postgresql.dialect()}[dialecto]
    fin = "\nGO\n" if dialecto == "mssql" else ";\n"
    partes = [f"-- Generado con: python -m etl ddl --dialecto {dialecto}\n"]
    for t in schema.metadata.sorted_tables:
        partes.append(str(CreateTable(t).compile(dialect=d)).strip() + fin)
        for idx in t.indexes:
            partes.append(str(CreateIndex(idx).compile(dialect=d)).strip() + fin)
    for vista in VISTAS.values():
        partes.append(vista.strip() + fin)
    return "\n".join(partes)


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.WARNING,
                        format="%(levelname)s %(name)s: %(message)s")
    if args.comando == "ddl":
        print(_ddl(args.dialecto))
        return EXIT_OK
    try:
        settings = cargar_settings(args.raiz, args.db_url)
        engine = crear_engine(settings.db_url)

        if args.comando == "init":
            clientes = listar_clientes(settings)
            inicializar(engine, settings, clientes)
            print(f"Base lista: {len(schema.metadata.tables)} tablas, {len(VISTAS)} vistas, "
                  f"{len(clientes)} clientes.")
            return EXIT_OK

        if args.comando == "catalogo":
            cliente = cargar_cliente(settings, args.cliente)
            with engine.begin() as conn:
                sincronizar_cliente(conn, cliente)
                r = cargar_catalogo(conn, cliente, Path(args.archivo))
            print(f"Catálogo de {cliente.nombre}: {r.insertadas} nuevas, {r.actualizadas} actualizadas. "
                  f"Empate del diccionario: {r.niveles}")
            return EXIT_OK

        if args.comando == "sin-catalogar":
            cliente = cargar_cliente(settings, args.cliente)
            with engine.connect() as conn:
                pendientes = combinaciones_sin_match(conn, cliente.id_cliente)
            print(f"{len(pendientes)} combinaciones sin catalogar para {cliente.nombre}:")
            for p in pendientes:
                print(f"  {p}")
            return EXIT_OK

        clientes = [c for c in listar_clientes(settings) if c.activo] if args.todos \
            else [cargar_cliente(settings, args.cliente)]

        def medios_de(c):
            return c.medios if args.medio == "todos" else [m for m in [args.medio] if m in c.medios]

        def periodos_de(c, m):
            if any([args.year, args.month, args.start, args.end]):
                return resolver_periodos(args.year, args.month, args.start, args.end)
            return periodos_disponibles(settings.carpeta_entrada, c.codigo, m)

        if args.comando == "analizar":
            for c in clientes:
                for m in medios_de(c):
                    r = analizar(settings, c, m, periodos_de(c, m))
                    if r.reporte is None:
                        print(f".. {c.codigo:<20} {m:<8} sin archivos")
                        continue
                    print(f"OK {c.codigo:<20} {m:<8} archivos={r.archivos} validas={r.filas_validas} "
                          f"rechazadas={r.filas_rechazadas} repetidas={r.filas_repetidas}\n"
                          f"      reporte: {r.reporte.relative_to(settings.raiz)}")
            return EXIT_OK

        if args.comando in ("verificar", "historico"):
            problemas = 0
            for c in clientes:
                if args.comando == "historico":
                    resultados, csv, md = historico(engine, settings, c, medios_de(c))
                else:
                    resultados = [verificar_mes(engine, settings, c, m, p)
                                  for m in medios_de(c) for p in periodos_de(c, m)]
                print(f"\n{c.nombre}")
                print(f"  {'medio':<8} {'periodo':<8} {'Excel':>7} {'base':>7} {'faltan':>7} {'sobran':>7}  estado")
                for r in resultados:
                    print(f"  {r.medio:<8} {r.periodo:<8} {r.filas_excel:>7} {r.filas_base:>7} "
                          f"{r.faltan:>7} {r.sobran:>7}  {r.estado}")
                    if r.detalle:
                        print(f"      {r.detalle}")
                    problemas += r.estado not in ("cuadra", "vacío")
                if args.comando == "historico":
                    print(f"  CSV: {csv.relative_to(settings.raiz)}\n  MD:  {md.relative_to(settings.raiz)}")
            print("\ntodo cuadra" if not problemas else f"\n{problemas} periodo(s) por revisar")
            return EXIT_OK if not problemas else EXIT_ERRORES

        # cargar
        periodos = resolver_periodos(args.year, args.month, args.start, args.end)
        plan = [(c, m, p) for c in clientes
                for m in (c.medios if args.medio == "todos" else [args.medio]) if m in c.medios
                for p in periodos]
        # Revisión previa: si algún mes tiene dos Excel se aborta ANTES de cargar nada.
        for c, m, p in plan:
            buscar_archivo(settings.carpeta_entrada, c.codigo, m, p)

        resultados = []
        for cliente in clientes:
            with engine.begin() as conn:
                sincronizar_cliente(conn, cliente)
            medios = cliente.medios if args.medio == "todos" else [args.medio]
            for medio in medios:
                if medio not in cliente.medios:
                    print(f".. {cliente.codigo}: el medio {medio} no está habilitado en su config")
                    continue
                for periodo in periodos:
                    r = cargar_mes(engine, settings, cliente, medio, periodo, reemplazar=args.reemplazar)
                    _imprimir(r)
                    resultados.append(r)
        errores = sum(r.estado == "ERROR" for r in resultados)
        cargadas = sum(r.filas_cargadas for r in resultados)
        print(f"\nResumen: {len(resultados)} meses revisados, {cargadas} filas cargadas, {errores} con error.")
        return EXIT_ERRORES if errores else EXIT_OK

    except MesDuplicadoError as exc:
        print(f"ABORTADO: {exc}", file=sys.stderr)
        return EXIT_ABORTADO
    except (ConfigError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return EXIT_USO
