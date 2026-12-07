import math

from etl.normalize import construir_llave, normalizar_texto


def test_mayusculas_acentos_y_espacios():
    assert normalizar_texto("  Analgésicos   para  niños ") == "ANALGESICOS PARA NIÑOS"


def test_conserva_enie():
    assert normalizar_texto("montaña") == "MONTAÑA"


def test_vacios_son_none():
    for valor in (None, "", "   ", math.nan, "N/A", "-"):
        assert normalizar_texto(valor) is None


def test_llave_con_comodines():
    assert construir_llave("Refrescos", "Burbuja Cola") == "REFRESCOS|BURBUJA COLA|*|*"
    assert construir_llave("refrescos ", "burbuja cola", "Cero", None) == "REFRESCOS|BURBUJA COLA|CERO|*"
