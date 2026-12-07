from datetime import date

import pandas as pd

from etl.config import cargar_settings
from etl.lectura import leer_excel
from etl.periodos import Periodo
from conftest import RAIZ


def _excel(tmp_path, filas):
    ruta = tmp_path / "08_impreso.xlsx"
    pd.DataFrame(filas).to_excel(ruta, index=False)
    return ruta


BASE = {"Date": date(2026, 8, 10), "Categoria": "Refrescos", "Marca": "Burbuja Cola", "Submarca": None,
        "Producto": None, "Channel": "Diario Capital", "Medio Impreso": "Periódico", "Inversion": 1000}


def test_clasifica_filas_validas_y_rechazadas(tmp_path):
    settings = cargar_settings(RAIZ)
    ruta = _excel(tmp_path, [
        BASE,
        {**BASE, "Marca": "  burbuja   cola "},           # válida, se normaliza igual
        {**BASE, "Date": date(2026, 7, 31)},             # otro mes
        {**BASE, "Inversion": "N/D"},                    # basura numérica
        {**BASE, "Inversion": -5},                       # negativa
        {**BASE, "Marca": None},                         # falta marca
        {k: None for k in BASE} | {"Date": "TOTAL"},     # fila de totales
    ])
    lect = leer_excel(ruta, settings.medios["impreso"], settings, Periodo(2026, 8))

    assert len(lect.validas) == 2
    assert set(lect.validas["marca"]) == {"BURBUJA COLA"}
    # submarca/producto vacíos heredan de la marca
    assert set(lect.validas["submarca"]) == {"BURBUJA COLA"}
    assert list(lect.validas["fila_origen"]) == [2, 3]
    motivos = list(lect.rechazadas["motivo"])
    assert motivos == ["fecha fuera de 2026-08", "inversión no numérica", "inversión negativa",
                       "falta marca", "falta categoria"]


def test_rechaza_archivo_sin_columnas_minimas(tmp_path):
    import pytest
    from etl.lectura import FormatoArchivoError
    settings = cargar_settings(RAIZ)
    ruta = _excel(tmp_path, [{"Fecha": "2026-08-01", "Algo": 1}])
    with pytest.raises(FormatoArchivoError):
        leer_excel(ruta, settings.medios["impreso"], settings, Periodo(2026, 8))
