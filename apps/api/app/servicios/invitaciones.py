"""Invitaciones personales a un torneo.

Cada invitación es para una persona y se responde una sola vez: confirma (queda inscrita) o rechaza.
Quién responde primero se decide en la base con una actualización condicional, así que dos clics a
la vez no pueden inscribir dos veces.
"""

from __future__ import annotations

import re
import secrets
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from sqlalchemy import func, or_, select, update
from sqlalchemy.orm import Session

from ..config import ajustes
from ..db import ahora
from ..esquemas import (
    InscripcionNueva,
    InvitacionAdmin,
    InvitacionPublica,
    InvitacionTorneo,
    JugadorNuevo,
    MiInscripcion,
)
from ..media import ErrorImagen
from ..media import procesar as procesar_imagen
from ..modelos import Ajuste, Invitacion, Jugador, Personaje, Torneo
from ..motor import NOMBRE_TIPO
from .comun import Conflicto, Invalido, NoEncontrado, auditar, cargar_torneo, sitio
from .estado import personaje_publico, torneo_publico
from .invitacion_imagen import DatosInvitacion, generar, limpiar
from .jugadores import crear_jugador, inscribir

CARPETA = "invitaciones"
# Rastreadores de previsualización y herramientas: no cuentan como visita de una persona.
NO_PERSONAS = re.compile(
    r"bot|crawl|spider|preview|facebookexternalhit|whatsapp|telegram|slack|discord|embedly|skype|"
    r"linkedin|pinterest|curl|wget|python|httpx|okhttp|node-fetch|undici|go-http",
    re.IGNORECASE,
)
VIGENTES = ("pendiente", "aceptada")


def estado_de(inv: Invitacion, momento: datetime | None = None) -> str:
    """aceptada y rechazada son definitivas; revocada y vencida solo aplican a las pendientes."""
    if inv.respuesta != "pendiente":
        return inv.respuesta
    if not inv.activa:
        return "revocada"
    if inv.expira is not None and inv.expira <= (momento or ahora()):
        return "vencida"
    return "pendiente"


def url_de(inv: Invitacion) -> str | None:
    base = ajustes().url_publica
    return f"{base}/i/{inv.token}" if base else None


def _ruta(relativa: str) -> Path:
    return ajustes().media / relativa


def _borrar_archivo(relativa: str | None) -> None:
    if relativa:
        _ruta(relativa).unlink(missing_ok=True)


def _fondo(t: Torneo) -> Path | None:
    """La portada del torneo, en la variante más chica que alcance para 1200 px; si no hay, el fondo por defecto."""
    if t.portada and t.portada.variantes:
        pares = sorted((int(a), r) for a, r in t.portada.variantes.items())
        ruta = next((r for a, r in pares if a >= 1200), pares[-1][1])
        archivo = _ruta(ruta)
        if archivo.exists():
            return archivo
    return None


def _renderizar(db: Session, inv: Invitacion, t: Torneo) -> None:
    """Genera la imagen con los datos de hoy. El nombre cambia cada vez para no chocar con cachés."""
    relativa = f"{CARPETA}/{inv.token}-{secrets.token_hex(3)}.jpg"
    generar(
        DatosInvitacion(
            marca=sitio(db).marca,
            titulo=t.titulo,
            organizador=inv.organizador,
            destinatario=inv.destinatario,
            fecha=t.fecha_inicio,
            zona=t.zona_horaria,
            lugar=t.lugar,
            fondo=_fondo(t),
        ),
        _ruta(relativa),
    )
    _borrar_archivo(inv.imagen)
    inv.imagen = relativa


def organizador_sugerido(db: Session) -> str:
    fila = db.get(Ajuste, "organizador")
    return str(fila.valor) if fila and fila.valor else ""


def _recordar_organizador(db: Session, nombre: str) -> None:
    fila = db.get(Ajuste, "organizador")
    if fila is None:
        db.add(Ajuste(clave="organizador", valor=nombre))
    else:
        fila.valor = nombre


def listar(db: Session, torneo_id: int) -> list[Invitacion]:
    return list(
        db.scalars(select(Invitacion).where(Invitacion.torneo_id == torneo_id).order_by(Invitacion.id.desc()))
    )


def por_token(db: Session, token: str) -> Invitacion:
    inv = db.scalar(select(Invitacion).where(Invitacion.token == token))
    if inv is None:
        raise NoEncontrado("Invitación")
    return inv


def _jugador_por_apodo(db: Session, nombre: str) -> Jugador | None:
    return db.scalar(select(Jugador).where(func.lower(Jugador.apodo) == nombre.lower()))


# ── alta ───────────────────────────────────────────────────────────────────
def _verificar_unica(
    db: Session, t: Torneo, nombre: str, jugador: Jugador | None, excluir_id: int | None = None
) -> None:
    """Una sola invitación vigente por persona y torneo."""
    for i in listar(db, t.id):
        if i.id == excluir_id or estado_de(i) not in VIGENTES:
            continue
        if (jugador is not None and i.jugador_id == jugador.id) or i.destinatario.lower() == nombre.lower():
            if i.respuesta == "aceptada" and i.inscripcion_id is None:
                raise Conflicto(
                    f"{nombre} ya había confirmado pero fue quitado del torneo: reabre su invitación."
                )
            raise Conflicto(
                f"Ya hay una invitación {'confirmada' if i.respuesta == 'aceptada' else 'pendiente'} para {nombre}."
            )


def crear(
    db: Session,
    admin: Any,
    torneo_id: int,
    destinatario: str,
    jugador_id: int | None,
    organizador: str,
    dias: int | None,
) -> Invitacion:
    t = cargar_torneo(db, torneo_id)
    nombre = limpiar(destinatario, 60)
    organiza = limpiar(organizador, 60)
    if not nombre:
        raise Conflicto("Escribe para quién es la invitación.")
    if not organiza:
        raise Conflicto("Escribe quién organiza el torneo.")
    if jugador_id is not None:
        jugador = db.get(Jugador, jugador_id)
        if jugador is None:
            raise NoEncontrado("Jugador")
    else:
        jugador = _jugador_por_apodo(db, nombre)
    if jugador is not None:
        if jugador.archivado:
            raise Conflicto(f"{jugador.apodo} está archivado en el catálogo.")
        nombre = jugador.apodo
        if any(i.jugador_id == jugador.id for i in t.inscripciones):
            raise Conflicto(f"{nombre} ya está inscrito en este torneo.")
    _verificar_unica(db, t, nombre, jugador)

    inv = Invitacion(
        torneo_id=t.id,
        token=secrets.token_urlsafe(8),
        destinatario=nombre,
        jugador_id=jugador.id if jugador else None,
        organizador=organiza,
        creada_por=getattr(admin, "usuario", None),
        expira=ahora() + timedelta(days=dias) if dias else None,
    )
    db.add(inv)
    db.flush()
    _renderizar(db, inv, t)
    _recordar_organizador(db, organiza)
    return inv


def crear_lote(
    db: Session, admin: Any, torneo_id: int, destinatarios: list[str], organizador: str, dias: int | None
) -> tuple[list[Invitacion], list[str]]:
    creadas: list[Invitacion] = []
    omitidas: list[str] = []
    vistos: set[str] = set()
    for crudo in destinatarios:
        nombre = limpiar(re.sub(r"^\s*(\d+[.)-]|[-*•])\s*", "", crudo), 60)
        if not nombre:
            continue
        if nombre.lower() in vistos:
            omitidas.append(f"{nombre}: está repetido en la lista")
            continue
        vistos.add(nombre.lower())
        try:
            with db.begin_nested():
                creadas.append(crear(db, admin, torneo_id, nombre, None, organizador, dias))
        except (Conflicto, NoEncontrado, Invalido) as e:
            omitidas.append(f"{nombre}: {e.mensaje}")
    return creadas, omitidas


# ── gestión ────────────────────────────────────────────────────────────────
def regenerar(db: Session, inv: Invitacion) -> None:
    if not inv.activa:
        raise Conflicto("La invitación está revocada. Reactívala para generar la imagen.")
    _renderizar(db, inv, cargar_torneo(db, inv.torneo_id))


def cambiar(db: Session, inv: Invitacion, cambios: dict[str, Any]) -> None:
    pendiente = inv.respuesta == "pendiente"
    rehacer = False
    if cambios.get("organizador") is not None:
        nombre = limpiar(cambios["organizador"], 60)
        if not nombre:
            raise Conflicto("Escribe quién organiza el torneo.")
        rehacer = nombre != inv.organizador
        inv.organizador = nombre
        _recordar_organizador(db, nombre)
    if cambios.get("destinatario") is not None:
        if not pendiente:
            raise Conflicto("La invitación ya fue respondida: no se puede cambiar a quién va dirigida.")
        if inv.jugador_id is not None:
            raise Conflicto("Está vinculada a un jugador del catálogo: su nombre sale de ahí.")
        nombre = limpiar(cambios["destinatario"], 60)
        if not nombre:
            raise Conflicto("Escribe para quién es la invitación.")
        if nombre != inv.destinatario:
            _verificar_unica(db, cargar_torneo(db, inv.torneo_id), nombre, None, excluir_id=inv.id)
            inv.destinatario = nombre
            rehacer = True
    if "expira" in cambios:
        if not pendiente:
            raise Conflicto("La invitación ya fue respondida: el vencimiento no aplica.")
        inv.expira = cambios["expira"]
    if cambios.get("activa") is not None and cambios["activa"] != inv.activa:
        if not pendiente:
            raise Conflicto("Solo se pueden revocar o reactivar invitaciones pendientes.")
        inv.activa = cambios["activa"]
        if inv.activa:
            rehacer = True
        else:
            _borrar_archivo(inv.imagen)
            inv.imagen = None
            rehacer = False
    if rehacer and inv.activa:
        _renderizar(db, inv, cargar_torneo(db, inv.torneo_id))


def reabrir(db: Session, inv: Invitacion) -> None:
    """Vuelve a dejar pendiente una invitación rechazada, o confirmada por alguien que ya no está inscrito."""
    quitado = inv.respuesta == "aceptada" and inv.inscripcion_id is None
    if inv.respuesta != "rechazada" and not quitado:
        raise Conflicto("Solo se reabren invitaciones rechazadas o de alguien que ya no está inscrito.")
    t = cargar_torneo(db, inv.torneo_id)
    if inv.jugador_id is not None and any(i.jugador_id == inv.jugador_id for i in t.inscripciones):
        raise Conflicto(f"{inv.destinatario} ya está inscrito en el torneo.")
    inv.respuesta = "pendiente"
    inv.respondida = None
    inv.motivo = None
    inv.inscripcion_id = None
    if inv.expira is not None and inv.expira <= ahora():
        inv.expira = None
    if inv.imagen is None and inv.activa:
        _renderizar(db, inv, t)


def borrar(db: Session, inv: Invitacion) -> None:
    _borrar_archivo(inv.imagen)
    db.delete(inv)


def borrar_archivos_de(t: Torneo) -> None:
    for inv in t.invitaciones:
        _borrar_archivo(inv.imagen)


# ── respuesta de la persona invitada ───────────────────────────────────────
def cierre_de(t: Torneo) -> str | None:
    """Motivo por el que ya no se puede confirmar, o None si todavía hay lugar."""
    if t.estado == "finalizado":
        return "El torneo ya terminó."
    if t.etapas and t.etapas[0].generada:
        return "Las inscripciones ya se cerraron: el torneo ya sorteó su primera etapa."
    if len(t.inscripciones) >= t.cupos:
        return "Se completaron los cupos."
    return None


def _reclamar(db: Session, inv: Invitacion, respuesta: str, motivo: str | None = None) -> None:
    """Pasa de pendiente a respondida en una sola sentencia. Si dos personas llegan a la vez, solo una gana."""
    momento = ahora()
    r = db.execute(
        update(Invitacion)
        .where(
            Invitacion.id == inv.id,
            Invitacion.respuesta == "pendiente",
            Invitacion.activa.is_(True),
            or_(Invitacion.expira.is_(None), Invitacion.expira > momento),
        )
        .values(respuesta=respuesta, respondida=momento, motivo=motivo)
    )
    if r.rowcount != 1:
        raise Conflicto("Esta invitación ya fue usada o dejó de estar vigente.")
    db.refresh(inv)


def _actor(inv: Invitacion) -> SimpleNamespace:
    return SimpleNamespace(id=None, usuario=f"Invitado · {inv.destinatario}"[:64])


def aceptar(
    db: Session,
    inv: Invitacion,
    apodo: str | None,
    personaje_id: int | None,
    bio: str | None = None,
    foto: bytes | None = None,
    foto_nombre: str | None = None,
) -> None:
    try:
        _reclamar(db, inv, "aceptada")
        t = cargar_torneo(db, inv.torneo_id)
        cierre = cierre_de(t)
        if cierre:
            raise Conflicto(cierre)
        if personaje_id is None:
            raise Invalido("Elige un personaje para la presentación.")
        personaje = db.get(Personaje, personaje_id)
        if personaje is None or not personaje.activo:
            raise Invalido("Ese personaje no está disponible.")
        imagen = None
        if foto:
            try:
                imagen = procesar_imagen(db, foto, "jugador", nombre=foto_nombre)
            except ErrorImagen as e:
                raise Invalido(str(e)) from e
        texto = (bio or "").strip()[:600] or None
        if inv.jugador_id is not None:
            jugador = db.get(Jugador, inv.jugador_id)
            if jugador is None:
                raise Conflicto("Tu perfil ya no existe en el catálogo. Avisa a quien te invitó.")
            # Un jugador del catálogo ya tiene su perfil: lo que ya está cargado no se pisa.
            if imagen is not None and jugador.foto is None:
                jugador.foto = imagen
            if texto and not jugador.bio:
                jugador.bio = texto
        else:
            nombre = limpiar(apodo, 60) or inv.destinatario
            if _jugador_por_apodo(db, nombre) is not None:
                raise Conflicto("Ese apodo ya lo usa otro jugador. Elige uno distinto.")
            jugador = crear_jugador(db, JugadorNuevo(apodo=nombre, personaje_id=personaje_id, bio=texto))
            jugador.foto = imagen
        if any(i.jugador_id == jugador.id for i in t.inscripciones):
            raise Conflicto("Ya estás inscrito en este torneo.")
        insc = inscribir(db, t.id, InscripcionNueva(jugador_id=jugador.id, personaje_id=personaje_id))
        inv.jugador_id = jugador.id
        inv.inscripcion_id = insc.id
        auditar(
            db,
            _actor(inv),
            "invitacion_aceptada",
            "invitacion",
            inv.id,
            f"{jugador.apodo} confirmó su asistencia (invitación de {inv.organizador})",
            t.id,
        )
        db.commit()
    except Exception:
        db.rollback()
        raise
    db.refresh(inv)


def rechazar(db: Session, inv: Invitacion, motivo: str | None) -> None:
    try:
        _reclamar(db, inv, "rechazada", limpiar(motivo, 200) or None)
        auditar(
            db,
            _actor(inv),
            "invitacion_rechazada",
            "invitacion",
            inv.id,
            f"{inv.destinatario} rechazó la invitación",
            inv.torneo_id,
        )
        db.commit()
    except Exception:
        db.rollback()
        raise
    db.refresh(inv)


def contar_visita(db: Session, inv: Invitacion, agente: str | None) -> None:
    if not agente or NO_PERSONAS.search(agente):
        return
    inv.visitas += 1
    inv.ultima_visita = ahora()


# ── salida ─────────────────────────────────────────────────────────────────
def admin_modelo(inv: Invitacion) -> InvitacionAdmin:
    insc = inv.inscripcion
    apodo = insc.jugador.apodo if insc else (inv.jugador.apodo if inv.jugador else None)
    return InvitacionAdmin(
        id=inv.id,
        torneo_id=inv.torneo_id,
        token=inv.token,
        destinatario=inv.destinatario,
        jugador_id=inv.jugador_id,
        organizador=inv.organizador,
        url=url_de(inv),
        imagen=f"/media/{inv.imagen}" if inv.imagen else None,
        estado=estado_de(inv),  # type: ignore[arg-type]
        creada=inv.creada,
        creada_por=inv.creada_por,
        expira=inv.expira,
        respondida=inv.respondida,
        motivo=inv.motivo,
        inscripcion_id=inv.inscripcion_id,
        apodo=apodo,
        personaje=insc.personaje.nombre if insc and insc.personaje else None,
        quitado=inv.respuesta == "aceptada" and inv.inscripcion_id is None,
        visitas=inv.visitas,
        ultima_visita=inv.ultima_visita,
    )


def publica(db: Session, inv: Invitacion) -> InvitacionPublica:
    t = cargar_torneo(db, inv.torneo_id)
    s = sitio(db)
    info = torneo_publico(t)
    pendiente = inv.respuesta == "pendiente"
    cierre = cierre_de(t) if pendiente else None
    personajes = []
    if pendiente and not cierre:
        filas = db.scalars(
            select(Personaje).where(Personaje.activo.is_(True)).order_by(Personaje.nombre)
        ).unique()
        personajes = [p for p in (personaje_publico(x) for x in filas) if p is not None]
    mia = None
    if inv.respuesta == "aceptada" and inv.inscripcion is not None:
        mia = MiInscripcion(
            apodo=inv.inscripcion.jugador.apodo, personaje=personaje_publico(inv.inscripcion.personaje)
        )
    return InvitacionPublica(
        token=inv.token,
        destinatario=inv.destinatario,
        organizador=inv.organizador,
        respuesta=inv.respuesta,  # type: ignore[arg-type]
        apodo_fijo=inv.jugador.apodo if inv.jugador else None,
        cierre=cierre,
        personajes=personajes,
        inscripcion=mia,
        imagen=f"/media/{inv.imagen}" if inv.imagen else None,
        base_publica=ajustes().url_publica or None,
        expira=inv.expira if pendiente else None,
        marca=s.marca,
        legal=s.legal,
        torneo=InvitacionTorneo(
            titulo=t.titulo,
            kicker=t.kicker,
            subtitulo=t.subtitulo,
            slug=t.slug,
            estado=t.estado,  # type: ignore[arg-type]
            es_actual=t.es_actual,
            publico=t.estado != "borrador",
            fecha_inicio=t.fecha_inicio,
            zona_horaria=t.zona_horaria,
            lugar=t.lugar,
            latitud=t.latitud,
            longitud=t.longitud,
            cupos=t.cupos,
            inscritos=len(t.inscripciones),
            portada=info.portada,
            formato=[NOMBRE_TIPO.get(e.tipo, e.tipo) for e in t.etapas],
        ),
    )
