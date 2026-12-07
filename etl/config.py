"""Carga de configuración (JSON) y secretos (.env).

* config/config.json        rutas, variable con la cadena de conexión y columnas por medio
* config/clientes/*.json    un archivo por cliente

La contraseña de la base NUNCA va en los JSON: se lee de la variable de entorno
indicada en config.json (normalmente definida en .env).
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

MEDIOS_VALIDOS = ("tv", "radio", "impreso", "digital")


class ConfigError(ValueError):
    """Configuración inválida o incompleta."""


@dataclass(frozen=True)
class MedioConfig:
    clave: str
    id_medio: int
    codigo: str
    nombre: str
    columnas: dict[str, str]
    requeridas: list[str]
    prefijos_rating: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class ClienteConfig:
    id_cliente: int
    codigo: str
    nombre: str
    medios: list[str]
    diccionario: str = "estandar"  # "estandar" | "extendido"
    activo: bool = True

    @property
    def usa_diccionario_extendido(self) -> bool:
        return self.diccionario == "extendido"


@dataclass(frozen=True)
class Settings:
    raiz: Path
    db_url: str
    carpeta_entrada: Path
    carpeta_reportes: Path
    carpeta_clientes: Path
    columnas_producto: dict[str, str]
    medios: dict[str, MedioConfig]
    tolerancia_inversion: float = 0.01


def _leer_json(ruta: Path) -> dict:
    try:
        with ruta.open(encoding="utf-8") as fh:
            return json.load(fh)
    except FileNotFoundError as exc:
        raise ConfigError(f"No existe el archivo de configuración: {ruta}") from exc
    except json.JSONDecodeError as exc:
        raise ConfigError(f"JSON inválido en {ruta}: {exc}") from exc


def cargar_settings(raiz: Path | str = ".", db_url: str | None = None) -> Settings:
    raiz = Path(raiz).resolve()
    load_dotenv(raiz / ".env")
    s = _leer_json(raiz / "config" / "config.json")

    medios = {}
    for clave, cfg in s["medios"].items():
        if clave not in MEDIOS_VALIDOS:
            raise ConfigError(f"Medio desconocido en config.json: {clave}")
        medios[clave] = MedioConfig(
            clave=clave,
            id_medio=cfg["id_medio"],
            codigo=cfg["codigo"],
            nombre=cfg["nombre"],
            columnas=cfg["columnas"],
            requeridas=cfg["requeridas"],
            prefijos_rating=cfg.get("prefijos_rating", {}),
        )

    url = db_url or os.getenv(s["db_url_env"]) or s["db_url_default"]
    if url.startswith("sqlite:///") and not url.startswith("sqlite:////"):
        # Ruta relativa de SQLite: relativa a la raíz del proyecto, no al cwd.
        rel = url.removeprefix("sqlite:///")
        if rel and rel != ":memory:":
            url = f"sqlite:///{raiz / rel}"

    return Settings(
        raiz=raiz,
        db_url=url,
        carpeta_entrada=raiz / s["carpetas"]["entrada"],
        carpeta_reportes=raiz / s["carpetas"]["reportes"],
        carpeta_clientes=raiz / s["carpetas"]["clientes"],
        columnas_producto=s["columnas_producto"],
        medios=medios,
        tolerancia_inversion=float(s.get("tolerancia_inversion", 0.01)),
    )


def carpeta_reporte(settings: "Settings", codigo_cliente: str, tipo: str) -> Path:
    """data/reportes/<cliente>/<tipo>/ (tipo: rechazadas, analisis, verificacion, historico)."""
    carpeta = settings.carpeta_reportes / codigo_cliente / tipo
    carpeta.mkdir(parents=True, exist_ok=True)
    return carpeta


def cargar_cliente(settings: Settings, codigo_o_ruta: str) -> ClienteConfig:
    """Acepta el código del cliente (busca config/clientes/<codigo>.json) o una ruta a un JSON."""
    ruta = Path(codigo_o_ruta)
    if ruta.suffix != ".json":
        ruta = settings.carpeta_clientes / f"{codigo_o_ruta}.json"
    c = _leer_json(ruta)

    faltan = {"id_cliente", "codigo", "nombre", "medios"} - c.keys()
    if faltan:
        raise ConfigError(f"{ruta}: faltan campos {sorted(faltan)}")
    invalidos = set(c["medios"]) - set(MEDIOS_VALIDOS)
    if invalidos:
        raise ConfigError(f"{ruta}: medios inválidos {sorted(invalidos)}")
    if c.get("diccionario", "estandar") not in ("estandar", "extendido"):
        raise ConfigError(f"{ruta}: 'diccionario' debe ser 'estandar' o 'extendido'")

    return ClienteConfig(
        id_cliente=int(c["id_cliente"]),
        codigo=c["codigo"],
        nombre=c["nombre"],
        medios=list(c["medios"]),
        diccionario=c.get("diccionario", "estandar"),
        activo=bool(c.get("activo", True)),
    )


def listar_clientes(settings: Settings) -> list[ClienteConfig]:
    return [cargar_cliente(settings, str(p)) for p in sorted(settings.carpeta_clientes.glob("*.json"))]
