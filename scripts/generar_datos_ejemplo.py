"""Genera Excel de ejemplo (clientes y marcas ficticias) para correr el pipeline sin datos reales.

    python scripts/generar_datos_ejemplo.py                 # jul-sep 2026, 200 filas por archivo
    python scripts/generar_datos_ejemplo.py --months 2026-01 2026-03 --filas 1000

Crea:
    data/entrada/<cliente>/<medio>/<YYYY>/<MM>_<medio>.xlsx
    data/catalogos/<cliente>.xlsx

Cada Excel trae a propósito "basura" realista para demostrar la validación: fila de totales,
fila en blanco, fecha de otro mes, inversión con texto, marca vacía y textos con acentos,
mayúsculas y espacios inconsistentes.
"""
from __future__ import annotations

import argparse
import calendar
import random
import sys
from datetime import date
from pathlib import Path

import pandas as pd

RAIZ = Path(__file__).resolve().parents[1]

# (categoria, sector, marca, compania, submarca, producto)
PORTAFOLIOS = {
    "bebidas_aurora": [
        ("Refrescos", "Bebidas", "Burbuja Cola", "Bebidas Aurora", "Burbuja Cola Original", "Burbuja Cola 600ml"),
        ("Refrescos", "Bebidas", "Burbuja Cola", "Bebidas Aurora", "Burbuja Cola Cero", "Burbuja Cola Cero 600ml"),
        ("Aguas", "Bebidas", "Fresquita", "Bebidas Aurora", "Fresquita Natural", "Fresquita 1L"),
        ("Jugos", "Bebidas", "Valle Sol", "Bebidas Aurora", "Valle Sol Naranja", "Valle Sol Naranja 1L"),
        ("Refrescos", "Bebidas", "Chispa Cola", "Competidor Uno", "Chispa Cola", "Chispa Cola 2L"),
        ("Cervezas", "Bebidas", "Montaña", "Cervecería del Valle", "Montaña Clara", "Montaña Clara 355ml"),
        ("Cervezas", "Bebidas", "Montaña", "Cervecería del Valle", "Montaña Oscura", "Montaña Oscura 355ml"),
    ],
    "laboratorios_delta": [
        ("Analgésicos", "Salud", "Dolorex", "Laboratorios Delta", "Dolorex Forte", "Dolorex Forte 20 tabs"),
        ("Analgésicos", "Salud", "Dolorex", "Laboratorios Delta", "Dolorex Infantil", "Dolorex Infantil Jarabe"),
        ("Antigripales", "Salud", "Gripanil", "Laboratorios Delta", "Gripanil Día", "Gripanil Día 12 caps"),
        ("Analgésicos", "Salud", "Calmagen", "Farma Competidora", "Calmagen", "Calmagen 10 tabs"),
        ("Vitaminas", "Salud", "Vitalix", "Nutri Global", "Vitalix", "Vitalix 30 caps"),
    ],
    "botanas_norte": [
        ("Botanas", "Alimentos", "Crujis", "Botanas del Norte", "Crujis Chile", "Crujis Chile 45g"),
        ("Botanas", "Alimentos", "Crujis", "Botanas del Norte", "Crujis Queso", "Crujis Queso 45g"),
        ("Sopas Instantáneas", "Alimentos", "Fideo Express", "Botanas del Norte", "Fideo Express Res", "Fideo Express Res 64g"),
        ("Botanas", "Alimentos", "Papitas Sol", "Snacks Competencia", "Papitas Sol", "Papitas Sol Sal 50g"),
    ],
}
# Marca que aparece solo a partir del último mes y NO está en el catálogo -> SIN_MATCH.
MARCA_NUEVA = {
    "bebidas_aurora": ("Refrescos", "Bebidas", "Kola Real", "Competidor Dos", "", ""),
    "laboratorios_delta": ("Antigripales", "Salud", "Respira+", "Farma Competidora", "", ""),
    "botanas_norte": ("Botanas", "Alimentos", "Totopos Rancho", "Snacks Competencia", "", ""),
}
MEDIOS_CLIENTE = {
    "bebidas_aurora": ["tv", "radio", "impreso", "digital"],
    "laboratorios_delta": ["tv", "radio", "digital"],
    "botanas_norte": ["tv", "impreso", "digital"],
}

CANALES_TV = ["Canal 2 Nacional", "Canal 5 Nacional", "Canal 7 Nacional", "Canal 9 Nacional", "Cable Deportes"]
PROGRAMAS = ["Noticiero Estelar", "Telenovela Noche", "Futbol en Vivo", "Matutino Hoy", "Pelicula Domingo"]
TIPOS_SPOT = ["Spot", "Mención", "Patrocinio", "Cortinilla"]
ESTACIONES = [("La Grande 98.5", "CDMX"), ("Radio Centro Norte", "Monterrey"), ("Éxitos 101", "Guadalajara")]
PUBLICACIONES = [("Diario Capital", "Periódico"), ("Revista Hogar", "Revista"), ("El Norte Hoy", "Periódico")]
SITIOS = [("Video Social", "videosocial.example", "Red Social"), ("Buscador Uno", "buscador.example", "Search"),
          ("Portal Noticias", "noticias.example", "Display")]


def _variar_texto(texto: str, rnd: random.Random) -> str:
    """Ensucia el texto como llega del proveedor: mayúsculas, espacios, sin acentos."""
    if not texto:
        return texto
    opcion = rnd.random()
    if opcion < 0.15:
        return texto.upper()
    if opcion < 0.25:
        return f"  {texto.lower()} "
    if opcion < 0.30:
        return texto.replace("á", "a").replace("é", "e").replace("í", "i").replace("ó", "o")
    return texto


def _fila_producto(prod, rnd):
    cat, sector, marca, compania, sub, producto = prod
    return {"Categoria": _variar_texto(cat, rnd), "Sector": sector, "SubSector": "",
            "Marca": _variar_texto(marca, rnd), "Compañia": compania,
            "Submarca": _variar_texto(sub, rnd), "Producto": producto}


def _fila_medio(medio: str, prod, fecha: date, rnd: random.Random) -> dict:
    base = {"Date": fecha, **_fila_producto(prod, rnd)}
    marca = prod[2]
    if medio == "tv":
        dur = rnd.choice([10, 20, 30])
        return {**base, "Channel": rnd.choice(CANALES_TV), "Program": rnd.choice(PROGRAMAS),
                "Tipo de Spot": rnd.choice(TIPOS_SPOT), "Version": f"{marca} {rnd.choice(['Verano', 'Familia', 'Promo'])} {dur}s",
                "Duration (Sec)": dur, "Inserciones": 1, "Inversion": round(rnd.uniform(15_000, 450_000), 2),
                "Rtg% HOGARES": round(rnd.uniform(0.5, 18), 2), "Rtg (000) HOGARES": round(rnd.uniform(50, 2500), 2),
                "Rtg% PERSONAS 18+": round(rnd.uniform(0.3, 12), 2), "Rtg (000) PERSONAS 18+": round(rnd.uniform(40, 3000), 2)}
    if medio == "radio":
        est, loc = rnd.choice(ESTACIONES)
        ins, dur = rnd.randint(1, 6), rnd.choice([20, 30])
        tarifa = round(rnd.uniform(800, 6000), 2)
        return {**base, "Estacion": est, "Localidad": loc, "Campaña": f"{marca} Radio", "Tipo de Spot": rnd.choice(TIPOS_SPOT),
                "Version": f"{marca} cuña {dur}s", "Cobertura": rnd.choice(["Local", "Nacional"]),
                "Inserciones": ins, "Duration (Sec)": dur, "Tarifa": tarifa, "Inversion": round(ins * tarifa, 2)}
    if medio == "impreso":
        pub, tipo = rnd.choice(PUBLICACIONES)
        return {**base, "Channel": pub, "Medio Impreso": tipo, "Tipo de Spot": rnd.choice(["Plana", "Media plana", "Cintillo"]),
                "Inversion": round(rnd.uniform(20_000, 180_000), 2)}
    if medio == "digital":
        canal, sitio, tipo = rnd.choice(SITIOS)
        inversion = round(rnd.uniform(2_000, 90_000), 2)
        return {**base, "Channel": canal, "Sitio Web": sitio, "Editor": canal, "Tipo de Spot": tipo,
                "Dispositivo": rnd.choice(["Mobile", "Desktop"]), "Pais": "México", "Campaña": f"{marca} Digital",
                "Version": f"{marca} banner {rnd.randint(1, 4)}", "Impactos": rnd.randint(10_000, 2_000_000),
                "Inserciones": rnd.randint(1, 50), "Inversion": inversion, "Valorizacion USD": round(inversion / 18.5, 6)}
    raise ValueError(medio)


def _basura(medio: str, year: int, month: int, plantilla: dict, rnd: random.Random) -> list[dict]:
    """Filas que el pipeline debe rechazar."""
    other_month = date(year - 1, 12, 15) if month == 1 else date(year, month - 1, 15)
    sin_marca = {**plantilla, "Marca": "  "}
    texto_en_inversion = {**plantilla, "Inversion": "N/D"}
    fuera_de_mes = {**plantilla, "Date": other_month}
    total = {k: None for k in plantilla} | {"Date": "TOTAL", "Inversion": 9_999_999}
    return [sin_marca, texto_en_inversion, fuera_de_mes, {k: None for k in plantilla}, total]


def generar_mes(cliente: str, medio: str, year: int, month: int, filas: int, last_month: bool,
                salida: Path, semilla: int) -> Path:
    rnd = random.Random(f"{semilla}-{cliente}-{medio}-{year}-{month}")
    productos = list(PORTAFOLIOS[cliente]) + ([MARCA_NUEVA[cliente]] if last_month else [])
    days = calendar.monthrange(year, month)[1]
    registros = [_fila_medio(medio, rnd.choice(productos), date(year, month, rnd.randint(1, days)), rnd)
                 for _ in range(filas)]
    registros += _basura(medio, year, month, registros[0], rnd)
    carpeta = salida / "entrada" / cliente / medio / str(year)
    carpeta.mkdir(parents=True, exist_ok=True)
    ruta = carpeta / f"{month:02d}_{medio}.xlsx"
    pd.DataFrame(registros).to_excel(ruta, index=False)
    return ruta


def generar_catalogos(salida: Path) -> list[Path]:
    carpeta = salida / "catalogos"
    carpeta.mkdir(parents=True, exist_ok=True)
    rutas = []

    # Cliente de bebidas: solo no alcohólicas. Reglas a nivel categoría+marca (comodín).
    filas = [
        ("Refrescos", "Burbuja Cola", "", "", "NO ALCOHOLICAS", "Refrescos de cola", "Burbuja", "NO"),
        ("Refrescos", "Burbuja Cola", "Burbuja Cola Cero", "", "NO ALCOHOLICAS", "Refrescos sin azúcar", "Burbuja Cero", "NO"),
        ("Aguas", "Fresquita", "", "", "NO ALCOHOLICAS", "Agua natural", "Fresquita", "NO"),
        ("Jugos", "Valle Sol", "", "", "NO ALCOHOLICAS", "Jugos", "Valle Sol", "NO"),
        ("Refrescos", "Chispa Cola", "", "", "NO ALCOHOLICAS", "Refrescos de cola", "Competencia Chispa", "NO"),
        ("Cervezas", "Montaña", "", "", "ALCOHOLICAS", "Cerveza", "Montaña", "SI"),
    ]
    cols = ["Categoria", "Marca", "Submarca", "Producto", "GrupoCliente", "CategoriaCliente", "MarcaCliente", "Excluir"]
    rutas.append(carpeta / "bebidas_aurora.xlsx")
    pd.DataFrame(filas, columns=cols).to_excel(rutas[-1], index=False)

    filas = [
        ("Botanas", "Crujis", "", "", "PROPIAS", "Botanas saladas", "Crujis", "NO"),
        ("Sopas Instantáneas", "Fideo Express", "", "", "PROPIAS", "Sopas", "Fideo Express", "NO"),
        ("Botanas", "Papitas Sol", "", "", "COMPETENCIA", "Botanas saladas", "Papitas Sol", "NO"),
    ]
    rutas.append(carpeta / "botanas_norte.xlsx")
    pd.DataFrame(filas, columns=cols).to_excel(rutas[-1], index=False)

    # Cliente con diccionario extendido: reglas a nivel producto y de competencia.
    filas = [
        ("Analgésicos", "Dolorex", "Dolorex Forte", "Dolorex Forte 20 tabs", "DOLOREX", "DOLOR", "ADULTO", "", "", "NO", "NO"),
        ("Analgésicos", "Dolorex", "Dolorex Infantil", "Dolorex Infantil Jarabe", "DOLOREX KIDS", "DOLOR", "PEDIATRICO", "", "", "NO", "NO"),
        ("Antigripales", "Gripanil", "", "", "GRIPANIL", "RESPIRATORIO", "ADULTO", "", "", "NO", "NO"),
        ("Analgésicos", "Calmagen", "", "", "CALMAGEN", "DOLOR", "ADULTO", "DOLOREX", "D", "SI", "NO"),
        ("Vitaminas", "Vitalix", "", "", "VITALIX", "OTROS", "", "", "I", "NO", "SI"),
    ]
    cols = ["Categoria", "Marca", "Submarca", "Producto", "MarcaDashboard", "Grupo", "Subgrupo",
            "CompetenciaDe", "TipoCompetencia", "ConsiderarCompetencia", "Excluir"]
    rutas.append(carpeta / "laboratorios_delta.xlsx")
    pd.DataFrame(filas, columns=cols).to_excel(rutas[-1], index=False)
    return rutas


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--months", nargs=2, default=["2026-07", "2026-09"], metavar=("FROM", "TO"))
    p.add_argument("--filas", type=int, default=200, help="filas válidas por archivo")
    p.add_argument("--salida", type=Path, default=RAIZ / "data")
    p.add_argument("--semilla", type=int, default=42)
    args = p.parse_args(argv)

    (a1, m1), (a2, m2) = (map(int, x.split("-")) for x in args.months)
    periodos = [(a, m) for a in range(a1, a2 + 1) for m in range(1, 13) if (a1, m1) <= (a, m) <= (a2, m2)]
    total = 0
    for cliente, medios in MEDIOS_CLIENTE.items():
        for medio in medios:
            for i, (year, month) in enumerate(periodos):
                generar_mes(cliente, medio, year, month, args.filas, i == len(periodos) - 1, args.salida, args.semilla)
                total += 1
    catalogos = generar_catalogos(args.salida)
    print(f"{total} Excel de medios y {len(catalogos)} catálogos en {args.salida}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
