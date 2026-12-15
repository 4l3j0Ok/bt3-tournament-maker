"""Configuración por variables de entorno."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path


def _lista(valor: str | None) -> list[str]:
    return [x.strip().lower() for x in (valor or "").split(",") if x.strip()]


def _bool(valor: str | None, defecto: bool = False) -> bool:
    if valor is None or valor == "":
        return defecto
    return valor.strip().lower() in ("1", "true", "si", "sí", "yes", "on")


@dataclass(frozen=True)
class Ajustes:
    datos: Path
    hosts_admin: list[str] = field(default_factory=list)
    url_publica: str = ""
    horas_sesion: int = 24 * 7
    cookie_segura: bool | None = None
    sembrar_ejemplo: bool = False
    max_subida_mb: int = 12

    @property
    def db(self) -> Path:
        return self.datos / "bt3.db"

    @property
    def media(self) -> Path:
        return self.datos / "media"

    @property
    def respaldos(self) -> Path:
        return self.datos / "respaldos"


@lru_cache
def ajustes() -> Ajustes:
    datos = Path(os.environ.get("BT3_DATOS") or Path(__file__).resolve().parents[1] / "data")
    segura = os.environ.get("BT3_COOKIE_SEGURA")
    return Ajustes(
        datos=datos,
        hosts_admin=_lista(os.environ.get("BT3_HOSTS_ADMIN")),
        url_publica=(os.environ.get("BT3_URL_PUBLICA") or "").rstrip("/"),
        horas_sesion=int(os.environ.get("BT3_HORAS_SESION") or 24 * 7),
        cookie_segura=None if segura in (None, "", "auto") else _bool(segura),
        sembrar_ejemplo=_bool(os.environ.get("BT3_SEMBRAR_EJEMPLO")),
        max_subida_mb=int(os.environ.get("BT3_MAX_SUBIDA_MB") or 12),
    )
