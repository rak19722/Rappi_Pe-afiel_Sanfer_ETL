from datetime import date

import pytest

from etl.periodos import Periodo, resolver_periodos


def test_mes_y_anio():
    assert resolver_periodos(year=2026, month=8) == [Periodo(2026, 8)]


def test_solo_mes_usa_anio_actual():
    assert resolver_periodos(month=3, today=date(2026, 12, 7)) == [Periodo(2026, 3)]


def test_anio_en_curso_llega_hasta_el_mes_actual():
    assert len(resolver_periodos(year=2026, today=date(2026, 10, 1))) == 10
    assert len(resolver_periodos(year=2025, today=date(2026, 10, 1))) == 12


def test_rango_que_cruza_anio():
    r = resolver_periodos(start="2025-11", end="2026-02")
    assert [str(p) for p in r] == ["2025-11", "2025-12", "2026-01", "2026-02"]


def test_periodo_datos():
    p = Periodo(2024, 2)
    assert (p.id, p.prefijo, p.fin, p.month_name) == (202402, "02_", date(2024, 2, 29), "FEBRERO")


@pytest.mark.parametrize("kwargs", [{}, {"month": 13, "year": 2026}, {"start": "2026-05", "end": "2026-01"},
                                    {"start": "2026-01"}, {"year": 2026, "start": "2026-01", "end": "2026-02"}])
def test_argumentos_invalidos(kwargs):
    with pytest.raises(ValueError):
        resolver_periodos(**kwargs)
