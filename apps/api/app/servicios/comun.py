"""Utilidades compartidas por los servicios."""

from __future__ import annotations

import re
import unicodedata
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.orm import Session, selectinload

from ..db import ahora
from ..esquemas import Sitio
from ..modelos import Ajuste, Auditoria, Etapa, Inscripcion, Torneo

TONOS = (18, 205, 42, 350, 268, 160, 120, 300)


class Conflicto(Exception):
    """La operación no se puede hacer en el estado actual (HTTP 409)."""

    def __init__(self, mensaje: str, datos: dict[str, Any] | None = None):
        super().__init__(mensaje)
        self.mensaje = mensaje
        self.datos = datos or {}


class NoEncontrado(Exception):
    def __init__(self, que: str = "Recurso"):
        super().__init__(f"{que} no encontrado.")
        self.mensaje = f"{que} no encontrado."


class Invalido(Exception):
    """Datos que pasan el esquema pero no tienen sentido (HTTP 422)."""

    def __init__(self, mensaje: str):
        super().__init__(mensaje)
        self.mensaje = mensaje


def slugificar(texto: str) -> str:
    base = unicodedata.normalize("NFD", texto.lower())
    base = "".join(c for c in base if unicodedata.category(c) != "Mn")
    base = re.sub(r"[^a-z0-9]+", "-", base).strip("-")
    return base[:70] or "sin-nombre"


def slug_unico(db: Session, modelo: Any, texto: str, excluir_id: int | None = None) -> str:
    base = slugificar(texto)
    candidato = base
    n = 2
    while True:
        consulta = select(modelo.id).where(modelo.slug == candidato)
        if excluir_id is not None:
            consulta = consulta.where(modelo.id != excluir_id)
        if db.scalar(consulta) is None:
            return candidato
        candidato = f"{base}-{n}"
        n += 1


def tono_de(jugador_id: int, tono: int | None = None) -> int:
    if tono is not None:
        return tono
    h = 0
    for c in str(jugador_id * 2654435761 % 2**32):
        h = (h * 31 + ord(c)) % 2**32
    return TONOS[h % len(TONOS)]


def tocar(db: Session, *torneo_ids: int) -> None:
    """Marca torneos como modificados: cambia su versión y avisa al sitio público."""
    ids = [i for i in torneo_ids if i is not None]
    if ids:
        db.execute(update(Torneo).where(Torneo.id.in_(ids)).values(actualizado=ahora()))


def tocar_por_jugador(db: Session, jugador_id: int) -> None:
    ids = db.scalars(select(Inscripcion.torneo_id).where(Inscripcion.jugador_id == jugador_id)).all()
    tocar(db, *ids)


def tocar_todos(db: Session) -> None:
    db.execute(update(Torneo).values(actualizado=ahora()))


def cargar_torneo(db: Session, torneo_id: int) -> Torneo:
    t = db.scalar(
        select(Torneo)
        .where(Torneo.id == torneo_id)
        .options(
            selectinload(Torneo.etapas).selectinload(Etapa.grupos),
            selectinload(Torneo.etapas).selectinload(Etapa.partidos),
            selectinload(Torneo.inscripciones),
        )
        .execution_options(populate_existing=True)
    )
    if t is None:
        raise NoEncontrado("Torneo")
    return t


def sitio(db: Session) -> Sitio:
    a = db.get(Ajuste, "sitio")
    return Sitio.model_validate(a.valor if a else {})


def auditar(
    db: Session,
    admin: Any,
    accion: str,
    entidad: str,
    entidad_id: int | None,
    resumen: str,
    torneo_id: int | None = None,
    antes: dict[str, Any] | None = None,
    despues: dict[str, Any] | None = None,
) -> Auditoria:
    registro = Auditoria(
        admin_id=getattr(admin, "id", None),
        usuario=getattr(admin, "usuario", None),
        accion=accion,
        entidad=entidad,
        entidad_id=entidad_id,
        torneo_id=torneo_id,
        resumen=resumen[:255],
        antes=antes,
        despues=despues,
    )
    db.add(registro)
    return registro
