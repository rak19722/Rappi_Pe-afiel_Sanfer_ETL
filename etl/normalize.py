"""Normalización de texto y construcción de llaves del diccionario."""
from __future__ import annotations

import re
import unicodedata

import pandas as pd

SEPARADOR_LLAVE = "|"
COMODIN = "*"
_ESPACIOS = re.compile(r"\s+")


def normalizar_texto(valor) -> str | None:
    """'  Pepsí   black ' -> 'PEPSI BLACK'. Vacíos y NaN -> None.

    Mayúsculas, sin acentos (la Ñ se conserva), sin espacios repetidos ni en los extremos.
    """
    if valor is None or (isinstance(valor, float) and pd.isna(valor)):
        return None
    texto = str(valor).strip()
    if not texto or texto.lower() in {"nan", "none", "null", "n/a", "-"}:
        return None
    texto = texto.upper().replace("Ñ", "\0")
    texto = unicodedata.normalize("NFKD", texto)
    texto = "".join(ch for ch in texto if not unicodedata.combining(ch))
    texto = texto.replace("\0", "Ñ")
    return _ESPACIOS.sub(" ", texto)


def normalizar_serie(serie: pd.Series) -> pd.Series:
    # map sobre valores únicos: en archivos grandes la misma marca se repite miles de veces.
    unicos = {v: normalizar_texto(v) for v in serie.dropna().unique()}
    return serie.map(unicos).astype("object").where(serie.notna(), None)


def construir_llave(categoria, marca, submarca=None, producto=None) -> str:
    """CATEGORIA|MARCA|SUBMARCA|PRODUCTO. Partes vacías se vuelven comodín '*'."""
    partes = [normalizar_texto(p) or COMODIN for p in (categoria, marca, submarca, producto)]
    return SEPARADOR_LLAVE.join(partes)


def llave_categoria_marca(categoria, marca) -> str:
    return construir_llave(categoria, marca, None, None)
