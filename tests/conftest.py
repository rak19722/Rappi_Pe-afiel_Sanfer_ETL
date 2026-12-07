import shutil
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))
sys.path.insert(0, str(RAIZ / "scripts"))

import generar_datos_ejemplo as gen  # noqa: E402
from etl.cli import main  # noqa: E402
from etl.config import cargar_settings  # noqa: E402
from etl.db import crear_engine  # noqa: E402


@pytest.fixture
def proyecto(tmp_path, monkeypatch):
    """Copia de la config + datos de ejemplo chicos + base SQLite nueva en una carpeta temporal."""
    monkeypatch.delenv("ETL_DB_URL", raising=False)
    shutil.copytree(RAIZ / "config", tmp_path / "config")
    datos = tmp_path / "data"
    for cliente, medios in gen.MEDIOS_CLIENTE.items():
        for medio in medios:
            for i, month in enumerate((7, 8)):
                gen.generar_mes(cliente, medio, 2026, month, filas=30, last_month=(i == 1), salida=datos, semilla=1)
    gen.generar_catalogos(datos)
    url = f"sqlite:///{tmp_path / 'test.db'}"

    def run(*args):
        return main(["--raiz", str(tmp_path), "--db-url", url, *args])

    assert run("init") == 0
    for cliente in gen.MEDIOS_CLIENTE:
        assert run("catalogo", "--cliente", cliente, "--archivo", str(datos / "catalogos" / f"{cliente}.xlsx")) == 0

    class P:
        raiz = tmp_path
        settings = cargar_settings(tmp_path, url)
        engine = crear_engine(url)
        cli = staticmethod(run)

    return P
