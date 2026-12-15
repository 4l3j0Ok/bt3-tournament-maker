"""Respaldos de la base con VACUUM INTO (consistentes aunque la base esté en uso)."""

from __future__ import annotations

import re
import sqlite3
from datetime import UTC, datetime
from pathlib import Path

from ..config import ajustes
from .comun import Invalido, NoEncontrado

NOMBRE = re.compile(r"^bt3-\d{8}-\d{6}(-[a-z]+)?\.db$")


def carpeta() -> Path:
    destino = ajustes().respaldos
    destino.mkdir(parents=True, exist_ok=True)
    return destino


def crear(motivo: str = "manual") -> Path:
    nombre = f"bt3-{datetime.now(UTC):%Y%m%d-%H%M%S}-{motivo}.db"
    destino = carpeta() / nombre
    con = sqlite3.connect(ajustes().db)
    try:
        con.execute("VACUUM INTO ?", (str(destino),))
    finally:
        con.close()
    return destino


def listar() -> list[dict]:
    salida = []
    for f in sorted(carpeta().glob("bt3-*.db"), reverse=True):
        st = f.stat()
        salida.append(
            {"nombre": f.name, "bytes": st.st_size, "creado": datetime.fromtimestamp(st.st_mtime, UTC)}
        )
    return salida


def ruta(nombre: str) -> Path:
    if not NOMBRE.match(nombre):
        raise Invalido("Nombre de respaldo no válido.")
    f = carpeta() / nombre
    if not f.exists():
        raise NoEncontrado("Respaldo")
    return f


def borrar(nombre: str) -> None:
    ruta(nombre).unlink()


def rotar(conservar: int = 14) -> int:
    automaticos = sorted(carpeta().glob("bt3-*-auto.db"), reverse=True)
    for f in automaticos[conservar:]:
        f.unlink(missing_ok=True)
    return max(0, len(automaticos) - conservar)
