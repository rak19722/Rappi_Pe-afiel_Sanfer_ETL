"""analizar (sin base), verificar e historico (solo lectura)."""
import pandas as pd
from sqlalchemy import text

from etl.analisis import analizar
from etl.carga import cargar_mes
from etl.config import cargar_cliente
from etl.periodos import Periodo
from etl.verificacion import historico, verificar_mes

JULIO = Periodo(2026, 7)


def _ruta(p, cliente, medio, mes=7):
    return p.settings.carpeta_entrada / cliente / medio / "2026" / f"{mes:02d}_{medio}.xlsx"


def test_analizar_no_toca_la_base_y_detecta_problemas(proyecto):
    ruta = _ruta(proyecto, "botanas_norte", "impreso")
    df = pd.read_excel(ruta)
    pd.concat([df, df.iloc[[0]]]).to_excel(ruta, index=False)  # una fila repetida

    cliente = cargar_cliente(proyecto.settings, "botanas_norte")
    r = analizar(proyecto.settings, cliente, "impreso", [JULIO, Periodo(2026, 8)])

    assert r.archivos == 2 and r.filas_rechazadas == 8 and r.filas_repetidas == 2
    hojas = pd.read_excel(r.reporte, sheet_name=None)
    assert {"resumen", "encabezados", "inconsistencias", "repetidas", "marcas", "productos"} <= set(hojas)
    assert "fecha fuera de 2026-07" in set(hojas["inconsistencias"]["motivo"])
    with proyecto.engine.connect() as c:
        assert c.execute(text("SELECT COUNT(*) FROM ARCHIVO")).scalar() == 0


def test_verificar_estados(proyecto):
    cliente = cargar_cliente(proyecto.settings, "bebidas_aurora")
    s, e = proyecto.settings, proyecto.engine
    assert verificar_mes(e, s, cliente, "radio", JULIO).estado == "sin cargar"

    cargar_mes(e, s, cliente, "radio", JULIO)
    assert verificar_mes(e, s, cliente, "radio", JULIO).estado == "cuadra"

    # Alguien borra 2 filas de la base -> incompleto, con CSV de detalle
    with e.begin() as c:
        c.execute(text("DELETE FROM RADIO WHERE id_radio IN (SELECT id_radio FROM RADIO LIMIT 2)"))
    r = verificar_mes(e, s, cliente, "radio", JULIO)
    assert (r.estado, r.faltan, r.sobran) == ("incompleto", 2, 0)
    assert pd.read_csv(r.detalle)["lado"].eq("falta en base").all()

    # El proveedor reemplaza el Excel con menos filas -> la base tiene de más
    cargar_mes(e, s, cliente, "radio", JULIO, reemplazar=True)
    ruta = _ruta(proyecto, "bebidas_aurora", "radio")
    pd.read_excel(ruta).iloc[5:].to_excel(ruta, index=False)
    r = verificar_mes(e, s, cliente, "radio", JULIO)
    assert (r.estado, r.faltan, r.sobran) == ("de más", 0, 5)


def test_historico_genera_tabla(proyecto):
    assert proyecto.cli("cargar", "--cliente", "botanas_norte", "--year", "2026", "--month", "7") == 0
    cliente = cargar_cliente(proyecto.settings, "botanas_norte")
    resultados, csv, md = historico(proyecto.engine, proyecto.settings, cliente, cliente.medios)

    estados = {(r.medio, r.periodo): r.estado for r in resultados}
    assert estados[("tv", "2026-07")] == "cuadra"
    assert estados[("tv", "2026-08")] == "sin cargar"
    assert len(pd.read_csv(csv)) == 6  # 3 medios x 2 meses
    assert "| tv | 2026-07 |" in md.read_text(encoding="utf-8")
    # El comando devuelve 1 porque hay meses sin cargar
    assert proyecto.cli("historico", "--cliente", "botanas_norte") == 1
