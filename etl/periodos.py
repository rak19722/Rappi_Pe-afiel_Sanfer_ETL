"""Resolución de periodos a partir de los argumentos de la CLI (month, year, ambos o rango)."""
from __future__ import annotations

import calendar
from dataclasses import dataclass
from datetime import date

MONTH_NAMES = ["ENERO", "FEBRERO", "MARZO", "ABRIL", "MAYO", "JUNIO", "JULIO",
               "AGOSTO", "SEPTIEMBRE", "OCTUBRE", "NOVIEMBRE", "DICIEMBRE"]


@dataclass(frozen=True, order=True)
class Periodo:
    year: int
    month: int

    @property
    def id(self) -> int:
        """YYYYMM, p. ej. 202608."""
        return self.year * 100 + self.month

    @property
    def month_name(self) -> str:
        return MONTH_NAMES[self.month - 1]

    @property
    def inicio(self) -> date:
        return date(self.year, self.month, 1)

    @property
    def fin(self) -> date:
        return date(self.year, self.month, calendar.monthrange(self.year, self.month)[1])

    @property
    def prefijo(self) -> str:
        """Prefijo esperado en el nombre del Excel: '08_'."""
        return f"{self.month:02d}_"

    def __str__(self) -> str:
        return f"{self.year}-{self.month:02d}"

    @classmethod
    def desde_texto(cls, texto: str) -> "Periodo":
        """'2026-08' -> Periodo(year=2026, month=8)."""
        try:
            year, month = texto.split("-")
            return cls.crear(int(year), int(month))
        except ValueError as exc:
            raise ValueError(f"Periodo inválido '{texto}', usa YYYY-MM") from exc

    @classmethod
    def crear(cls, year: int, month: int) -> "Periodo":
        if not 1 <= month <= 12:
            raise ValueError(f"month fuera de rango: {month}")
        if not 2000 <= year <= 2100:
            raise ValueError(f"year fuera de rango: {year}")
        return cls(year, month)


def resolver_periodos(year: int | None = None, month: int | None = None,
                      start: str | None = None, end: str | None = None,
                      today: date | None = None) -> list[Periodo]:
    """Combina los argumentos de la CLI en una lista ordenada de periodos.

    --year 2026 --month 8          -> [2026-08]
    --year 2026                    -> los 12 meses de 2026 (o hasta el mes actual si es el año en curso)
    --month 8                      -> agosto del año actual
    --from 2026-06 --to 2026-09    -> 4 periodos
    """
    today = today or date.today()
    if start or end:
        if year or month:
            raise ValueError("Usa --from/--to o --year/--month, no ambos")
        if not (start and end):
            raise ValueError("--from y --to van juntos")
        ini, fin = Periodo.desde_texto(start), Periodo.desde_texto(end)
        if ini > fin:
            raise ValueError(f"Rango invertido: {ini} > {fin}")
        periodos, actual = [], ini
        while actual <= fin:
            periodos.append(actual)
            actual = Periodo(actual.year + actual.month // 12, actual.month % 12 + 1)
        return periodos
    if month and year:
        return [Periodo.crear(year, month)]
    if month:
        return [Periodo.crear(today.year, month)]
    if year:
        last_month = today.month if year == today.year else 12
        return [Periodo.crear(year, m) for m in range(1, last_month + 1)]
    raise ValueError("Indica --month, --year, ambos, o un rango --from/--to")
