"""API pública: lo que muestra el sitio. Nunca expone borradores salvo con token de vista previa."""

from __future__ import annotations

import secrets
from typing import Annotated

from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import PlainTextResponse
from sqlalchemy import select

from .. import media
from ..config import ajustes
from ..esquemas import (
    EstadoPublico,
    InvitacionPublica,
    InvitacionRechazar,
    PerfilJugador,
    Salon,
    Sitio,
    TorneoResumen,
    Version,
)
from ..modelos import Personaje, Solicitud, Torneo
from ..seguridad import limite_invitaciones
from ..servicios import estado as svc
from ..servicios import invitaciones as invs
from ..servicios import jugadores as jug
from ..servicios import mensajes
from ..servicios.comun import NoEncontrado
from ..servicios.comun import sitio as sitio_actual
from .dependencias import DB, host_de, ip_de

router = APIRouter(prefix="/public", tags=["publico"])


@router.get("/torneos/{slug}/formulario")
def formulario_solicitud(slug: str, db: DB):
    t, _ = _torneo(db, slug, None)
    if t.estado != "inscripciones" or invs.cierre_de(t):
        raise HTTPException(status_code=409, detail="Las inscripciones no están abiertas.")
    personajes = db.scalars(
        select(Personaje).where(Personaje.activo.is_(True)).order_by(Personaje.nombre)
    ).unique()
    return {"titulo": t.titulo, "personajes": [{"id": p.id, "nombre": p.nombre} for p in personajes]}


@router.post("/torneos/{slug}/solicitudes", status_code=201)
async def crear_solicitud(
    slug: str,
    request: Request,
    db: DB,
    apodo: Annotated[str, Form(max_length=60)],
    contacto: Annotated[str, Form(max_length=120)],
    origen: Annotated[str, Form(max_length=600)],
    personaje_id: Annotated[int | None, Form()] = None,
    bio: Annotated[str | None, Form(max_length=600)] = None,
    foto: Annotated[UploadFile | None, File()] = None,
):
    t, _ = _torneo(db, slug, None)
    if t.estado != "inscripciones" or invs.cierre_de(t):
        raise HTTPException(status_code=409, detail="Las inscripciones no están abiertas.")
    clave = f"solicitud:{ip_de(request)}"
    espera = limite_invitaciones.espera(clave)
    if espera:
        raise HTTPException(status_code=429, detail="Demasiados envíos. Inténtalo más tarde.")
    if not apodo.strip() or not contacto.strip() or not origen.strip():
        raise HTTPException(status_code=422, detail="Completa el apodo, contacto y cómo conociste el torneo.")
    if personaje_id is None:
        raise HTTPException(status_code=422, detail="Elige un personaje para la presentación.")
    personaje = db.get(Personaje, personaje_id)
    if not personaje or not personaje.activo:
        raise HTTPException(status_code=422, detail="Ese personaje no está disponible.")
    imagen = None
    if foto and foto.filename:
        datos = await foto.read(ajustes().max_subida_mb * 1024 * 1024 + 1)
        try:
            imagen = media.procesar(db, datos, "jugador", nombre=foto.filename)
        except media.ErrorImagen as e:
            raise HTTPException(status_code=422, detail=str(e)) from e
    solicitud = Solicitud(
        torneo_id=t.id,
        apodo=apodo.strip(),
        contacto=contacto.strip(),
        origen=origen.strip(),
        personaje_id=personaje_id,
        bio=(bio or "").strip() or None,
        foto_id=imagen.id if imagen else None,
    )
    db.add(solicitud)
    db.commit()
    limite_invitaciones.fallo(clave)
    return {"estado": "pendiente"}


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


def _invitacion(db: DB, request: Request, token: str):
    """Busca la invitación frenando a quien prueba códigos al azar. Revocadas y vencidas dan 410."""
    clave = f"inv:{ip_de(request)}"
    espera = limite_invitaciones.espera(clave)
    if espera:
        raise HTTPException(
            status_code=429,
            detail=f"Demasiados intentos. Espera {espera} segundos.",
            headers={"Retry-After": str(espera)},
        )
    try:
        inv = invs.por_token(db, token)
    except NoEncontrado:
        limite_invitaciones.fallo(clave)
        raise
    if invs.estado_de(inv) in ("revocada", "vencida"):
        raise HTTPException(status_code=410, detail="invitacion_no_disponible")
    return inv


@router.get("/invitaciones/{token}", response_model=InvitacionPublica)
def invitacion(token: str, request: Request, db: DB) -> InvitacionPublica:
    inv = _invitacion(db, request, token)
    invs.contar_visita(db, inv, request.headers.get("user-agent"))
    db.commit()
    return invs.publica(db, inv)


@router.post("/invitaciones/{token}/aceptar", response_model=InvitacionPublica)
async def aceptar_invitacion(
    token: str,
    request: Request,
    db: DB,
    apodo: Annotated[str | None, Form(max_length=60)] = None,
    personaje_id: Annotated[int | None, Form()] = None,
    bio: Annotated[str | None, Form(max_length=600)] = None,
    foto: Annotated[UploadFile | None, File()] = None,
) -> InvitacionPublica:
    inv = _invitacion(db, request, token)
    datos = None
    if foto is not None and foto.filename:
        limite = ajustes().max_subida_mb * 1024 * 1024
        datos = await foto.read(limite + 1)
        if len(datos) > limite:
            raise HTTPException(
                status_code=422, detail=f"La imagen pesa más de {ajustes().max_subida_mb} MB."
            )
    invs.aceptar(db, inv, apodo, personaje_id, bio, datos, foto.filename if datos else None)
    return invs.publica(db, inv)


@router.post("/invitaciones/{token}/rechazar", response_model=InvitacionPublica)
def rechazar_invitacion(token: str, datos: InvitacionRechazar, request: Request, db: DB) -> InvitacionPublica:
    inv = _invitacion(db, request, token)
    invs.rechazar(db, inv, datos.motivo)
    return invs.publica(db, inv)


@router.get("/jugadores/{slug}", response_model=PerfilJugador)
def jugador(slug: str, db: DB) -> PerfilJugador:
    return jug.perfil(db, slug)


@router.get("/salon", response_model=Salon)
def salon(db: DB) -> Salon:
    return jug.salon(db)
