"""Conexión a SQLite (modo WAL) y sesión por petición."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import DateTime, create_engine, event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker
from sqlalchemy.types import TypeDecorator

from .config import ajustes


class FechaUTC(TypeDecorator[datetime]):
    """Guarda siempre en UTC y devuelve fechas con zona horaria."""

    impl = DateTime
    cache_ok = True

    def process_bind_param(self, value: datetime | None, dialect: Any) -> datetime | None:
        if value is None:
            return None
        if value.tzinfo is None:
            value = value.replace(tzinfo=UTC)
        return value.astimezone(UTC).replace(tzinfo=None)

    def process_result_value(self, value: datetime | None, dialect: Any) -> datetime | None:
        return value.replace(tzinfo=UTC) if value is not None else None


class Base(DeclarativeBase):
    type_annotation_map = {datetime: FechaUTC}


def ahora() -> datetime:
    return datetime.now(UTC)


_motor: Engine | None = None
_fabrica: sessionmaker[Session] | None = None


def motor() -> Engine:
    global _motor, _fabrica
    if _motor is None:
        cfg = ajustes()
        cfg.datos.mkdir(parents=True, exist_ok=True)
        _motor = create_engine(f"sqlite:///{cfg.db}", connect_args={"check_same_thread": False})

        @event.listens_for(_motor, "connect")
        def _pragmas(conexion: Any, _registro: Any) -> None:
            cursor = conexion.cursor()
            cursor.execute("PRAGMA journal_mode=WAL")
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.execute("PRAGMA busy_timeout=5000")
            cursor.execute("PRAGMA synchronous=NORMAL")
            cursor.close()

        _fabrica = sessionmaker(_motor, expire_on_commit=False)
    return _motor


def reiniciar_motor() -> None:
    """Cierra la conexión (para pruebas o tras restaurar un respaldo)."""
    global _motor, _fabrica
    if _motor is not None:
        _motor.dispose()
    _motor = None
    _fabrica = None


def nueva_sesion() -> Session:
    motor()
    assert _fabrica is not None
    return _fabrica()


def sesion_db() -> Iterator[Session]:
    with nueva_sesion() as s:
        yield s
