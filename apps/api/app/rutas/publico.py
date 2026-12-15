"""API pública: lo que muestra el sitio. Nunca expone borradores salvo con token de vista previa."""

from __future__ import annotations

import secrets

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import PlainTextResponse
from sqlalchemy import select

from ..config import ajustes
from ..esquemas import EstadoPublico, PerfilJugador, Salon, Sitio, TorneoResumen, Version
from ..modelos import Torneo
from ..servicios import estado as svc
from ..servicios import jugadores as jug
from ..servicios import mensajes
from ..servicios.comun import sitio as sitio_actual
from .dependencias import DB, host_de

router = APIRouter(prefix="/public", tags=["publico"])


def _torneo(db: DB, slug: str, previa: str | None) -> tuple[Torneo, bool]:
    t = db.scalar(select(Torneo).where(Torneo.slug == slug))
    if t is None:
        raise HTTPException(status_code=404, detail="Torneo no encontrado.")
    if t.estado == "borrador":
        if not previa or not t.vista_previa or not secrets.compare_digest(previa, t.vista_previa):
            raise HTTPException(status_code=404, detail="Torneo no encontrado.")
        return t, True
    return t, False


def _actual(db: DB) -> Torneo:
    t = svc.torneo_actual(db)
    if t is None:
        raise HTTPException(status_code=404, detail="sin_torneo")
    return t


@router.get("/sitio", response_model=Sitio)
def sitio(db: DB) -> Sitio:
    return sitio_actual(db)


@router.get("/actual", response_model=EstadoPublico)
def actual(db: DB) -> EstadoPublico:
    return svc.estado_publico(db, _actual(db).id)


@router.get("/actual/version", response_model=Version)
def actual_version(db: DB) -> Version:
    return Version(version=svc.version(_actual(db)))


@router.get("/torneos", response_model=list[TorneoResumen])
def torneos(db: DB) -> list[TorneoResumen]:
    filas = db.scalars(
        select(Torneo)
        .where(Torneo.estado != "borrador")
        .order_by(Torneo.fecha_inicio.desc(), Torneo.id.desc())
    )
    return [svc.resumen(db, t) for t in filas]


@router.get("/torneos/{slug}", response_model=EstadoPublico)
def torneo(slug: str, db: DB, previa: str | None = None) -> EstadoPublico:
    t, es_previa = _torneo(db, slug, previa)
    return svc.estado_publico(db, t.id, vista_previa=es_previa)


@router.get("/torneos/{slug}/version", response_model=Version)
def torneo_version(slug: str, db: DB, previa: str | None = None) -> Version:
    t, _ = _torneo(db, slug, previa)
    return Version(version=svc.version(t))


@router.get("/torneos/{slug}/calendario.ics", response_class=PlainTextResponse)
def calendario(slug: str, request: Request, db: DB) -> PlainTextResponse:
    t, _ = _torneo(db, slug, None)
    e = svc.estado_publico(db, t.id)
    base = ajustes().url_publica or f"https://{host_de(request)}"
    cuerpo = mensajes.ics(e, f"{base}/torneos/{t.slug}", dominio=host_de(request) or "bt3")
    return PlainTextResponse(
        cuerpo,
        media_type="text/calendar; charset=utf-8",
        headers={"Content-Disposition": f'inline; filename="{t.slug}.ics"', "Cache-Control": "max-age=300"},
    )


@router.get("/jugadores/{slug}", response_model=PerfilJugador)
def jugador(slug: str, db: DB) -> PerfilJugador:
    return jug.perfil(db, slug)


@router.get("/salon", response_model=Salon)
def salon(db: DB) -> Salon:
    return jug.salon(db)
