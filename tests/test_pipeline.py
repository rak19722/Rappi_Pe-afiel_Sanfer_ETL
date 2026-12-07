"""Pruebas de punta a punta sobre SQLite con los datos de ejemplo."""
import shutil

import pandas as pd
import pytest
from sqlalchemy import text

from etl import carga
from etl.carga import cargar_mes
from etl.config import cargar_cliente
from etl.periodos import Periodo


def q(p, sql):
    with p.engine.connect() as c:
        return c.execute(text(sql)).all()


def test_carga_completa_y_vistas(proyecto):
    assert proyecto.cli("cargar", "--todos", "--year", "2026", "--month", "7") == 0
    # 30 válidas por archivo, 10 archivos (cliente x medio) en julio
    assert q(proyecto, "SELECT SUM(filas_cargadas), SUM(filas_rechazadas) FROM ARCHIVO")[0] == (300, 40)
    # El cliente de bebidas nunca ve cerveza aunque esté cargada
    assert q(proyecto, "SELECT COUNT(*) FROM vw_base_universal WHERE id_cliente = 1 AND categoria = 'CERVEZAS'")[0][0] == 0
    assert q(proyecto, "SELECT COUNT(*) FROM TV_SPOT t JOIN DICCIONARIO d ON d.id_diccionario = t.id_diccionario "
                       "JOIN CATEGORIA c ON c.id_categoria = d.id_categoria WHERE c.categoria = 'CERVEZAS'")[0][0] > 0
    # Lo visible + lo oculto = lo cargado
    visibles = q(proyecto, "SELECT COUNT(*) FROM vw_base_universal")[0][0]
    ocultas = q(proyecto, "SELECT SUM(filas_excluidas) FROM ARCHIVO")[0][0]
    assert visibles + ocultas == 300
    # Cada spot de TV tiene sus 2 targets
    assert q(proyecto, "SELECT COUNT(*) FROM TV_RATING")[0][0] == 2 * q(proyecto, "SELECT COUNT(*) FROM TV_SPOT")[0][0]


def test_reutiliza_ids_de_marcas(proyecto):
    assert proyecto.cli("cargar", "--todos", "--from", "2026-07", "--to", "2026-08") == 0
    marcas = q(proyecto, "SELECT marca, COUNT(*) FROM MARCA GROUP BY marca HAVING COUNT(*) > 1")
    assert marcas == []
    # 'Burbuja Cola' llega como 'BURBUJA COLA', '  burbuja cola ' etc. y es una sola marca
    assert q(proyecto, "SELECT COUNT(*) FROM MARCA WHERE marca LIKE '%BURBUJA%'")[0][0] == 1


def test_mismo_archivo_no_se_carga_dos_veces(proyecto):
    assert proyecto.cli("cargar", "--cliente", "bebidas_aurora", "--medio", "tv", "--year", "2026", "--month", "7") == 0
    antes = q(proyecto, "SELECT COUNT(*) FROM TV_SPOT")[0][0]
    cliente = cargar_cliente(proyecto.settings, "bebidas_aurora")
    r = cargar_mes(proyecto.engine, proyecto.settings, cliente, "tv", Periodo(2026, 7))
    assert r.estado == "OMITIDO"
    assert q(proyecto, "SELECT COUNT(*) FROM TV_SPOT")[0][0] == antes


def test_solo_carga_filas_faltantes_cuando_el_excel_crece(proyecto):
    cliente = cargar_cliente(proyecto.settings, "botanas_norte")
    ruta = proyecto.settings.carpeta_entrada / "botanas_norte" / "impreso" / "2026" / "07_impreso.xlsx"
    primera = cargar_mes(proyecto.engine, proyecto.settings, cliente, "impreso", Periodo(2026, 7))
    assert primera.filas_cargadas == 30

    # El proveedor agrega 3 filas al final del mismo Excel y lo vuelve a subir
    df = pd.read_excel(ruta)
    extra = df.dropna(subset=["Marca"]).head(3).assign(Date=pd.Timestamp("2026-07-30"))
    pd.concat([df, extra]).to_excel(ruta, index=False)

    segunda = cargar_mes(proyecto.engine, proyecto.settings, cliente, "impreso", Periodo(2026, 7))
    assert segunda.estado == "CARGADO"
    assert segunda.filas_cargadas == 3
    assert segunda.filas_duplicadas == 30
    assert q(proyecto, "SELECT COUNT(*) FROM IMPRESO WHERE id_cliente = 3")[0][0] == 33


def test_reemplazar_sustituye_el_mes(proyecto):
    cliente = cargar_cliente(proyecto.settings, "laboratorios_delta")
    ruta = proyecto.settings.carpeta_entrada / "laboratorios_delta" / "tv" / "2026" / "07_tv.xlsx"
    assert cargar_mes(proyecto.engine, proyecto.settings, cliente, "tv", Periodo(2026, 7)).filas_cargadas == 30

    # El proveedor corrige el archivo: quita 10 filas y cambia inversiones
    df = pd.read_excel(ruta).iloc[10:]
    df["Inversion"] = pd.to_numeric(df["Inversion"], errors="coerce") * 2
    df.to_excel(ruta, index=False)

    r = cargar_mes(proyecto.engine, proyecto.settings, cliente, "tv", Periodo(2026, 7), reemplazar=True)
    assert r.estado == "CARGADO"
    assert q(proyecto, "SELECT COUNT(*) FROM TV_SPOT")[0][0] == r.filas_cargadas == 20
    assert q(proyecto, "SELECT COUNT(*) FROM TV_RATING")[0][0] == 40
    assert q(proyecto, "SELECT estado FROM ARCHIVO ORDER BY id_archivo") == [("REEMPLAZADO",), ("CARGADO",)]


def test_dos_excel_del_mismo_mes_aborta_sin_cargar_nada(proyecto):
    carpeta = proyecto.settings.carpeta_entrada / "bebidas_aurora" / "radio" / "2026"
    shutil.copy(carpeta / "07_radio.xlsx", carpeta / "07_radio_corregido.xlsx")
    assert proyecto.cli("cargar", "--todos", "--year", "2026", "--month", "7") == 3
    assert q(proyecto, "SELECT COUNT(*) FROM ARCHIVO")[0][0] == 0


def test_rollback_si_la_validacion_no_cuadra(proyecto, monkeypatch):
    def validar_que_falla(*_a, **_k):
        raise carga.ValidacionError("inversión no cuadra")
    monkeypatch.setattr(carga, "_validar", validar_que_falla)

    cliente = cargar_cliente(proyecto.settings, "bebidas_aurora")
    r = cargar_mes(proyecto.engine, proyecto.settings, cliente, "tv", Periodo(2026, 7))
    assert r.estado == "ERROR"
    assert q(proyecto, "SELECT COUNT(*) FROM TV_SPOT")[0][0] == 0
    assert q(proyecto, "SELECT COUNT(*) FROM MARCA")[0][0] == 0  # las dimensiones también se revierten
    assert q(proyecto, "SELECT estado, mensaje_error FROM ARCHIVO") == [
        ("ERROR", "ValidacionError: inversión no cuadra")]

    # Corregido el problema, el mismo archivo sí se puede cargar (el ERROR no cuenta como cargado)
    monkeypatch.undo()
    assert cargar_mes(proyecto.engine, proyecto.settings, cliente, "tv", Periodo(2026, 7)).estado == "CARGADO"


def test_catalogo_nuevo_vuelve_visible_una_marca(proyecto):
    assert proyecto.cli("cargar", "--cliente", "bebidas_aurora", "--medio", "tv", "--year", "2026", "--month", "8") == 0
    sql = "SELECT COUNT(*) FROM vw_tv WHERE marca = 'KOLA REAL'"
    assert q(proyecto, sql)[0][0] == 0  # no está catalogada todavía

    ruta = proyecto.raiz / "data" / "catalogos" / "bebidas_aurora.xlsx"
    cat = pd.read_excel(ruta)
    nueva = pd.DataFrame([{"Categoria": "Refrescos", "Marca": "Kola Real", "GrupoCliente": "NO ALCOHOLICAS",
                           "MarcaCliente": "Competencia Kola", "Excluir": "NO"}])
    pd.concat([cat, nueva]).to_excel(ruta, index=False)
    assert proyecto.cli("catalogo", "--cliente", "bebidas_aurora", "--archivo", str(ruta)) == 0

    assert q(proyecto, sql)[0][0] > 0
    assert q(proyecto, "SELECT DISTINCT marca_cliente FROM vw_tv WHERE marca = 'KOLA REAL'") == [("COMPETENCIA KOLA",)]


def test_diccionario_extendido(proyecto):
    assert proyecto.cli("cargar", "--cliente", "laboratorios_delta", "--medio", "tv", "--year", "2026", "--month", "7") == 0
    marcas = {m for (m,) in q(proyecto, "SELECT DISTINCT marca FROM vw_tv WHERE id_cliente = 2")}
    assert "VITALIX" not in marcas          # excluida en su catálogo
    assert {"DOLOREX", "CALMAGEN", "GRIPANIL"} <= marcas
    competencia = q(proyecto, "SELECT DISTINCT competencia_de, tipo_competencia FROM vw_diccionario_visible "
                              "WHERE marca = 'CALMAGEN'")
    assert competencia == [("DOLOREX", "D")]  # competencia directa de Dolorex


@pytest.mark.parametrize("args", [["cargar", "--cliente", "no_existe", "--month", "7", "--year", "2026"],
                                  ["cargar", "--todos"]])
def test_errores_de_uso(proyecto, args):
    assert proyecto.cli(*args) == 2
