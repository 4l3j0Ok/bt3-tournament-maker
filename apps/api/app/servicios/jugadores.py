"""Catálogo global de jugadores, inscripciones, personajes e historial."""

from __future__ import annotations

import random
import re
from collections import defaultdict
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..esquemas import (
    Cara,
    FilaSalon,
    InscripcionNueva,
    JugadorNuevo,
    ParticipacionJugador,
    PerfilJugador,
    Salon,
)
from ..modelos import Etapa, Inscripcion, Jugador, Personaje, Torneo
from .comun import Conflicto, Invalido, NoEncontrado, cargar_torneo, slug_unico, slugificar, tocar
from .estado import calcular_torneo, jugador_breve, orden_inscripciones, personaje_publico, resumen


def crear_jugador(db: Session, datos: JugadorNuevo) -> Jugador:
    if datos.personaje_id is not None and db.get(Personaje, datos.personaje_id) is None:
        raise Invalido("El personaje no existe.")
    j = Jugador(slug=slug_unico(db, Jugador, datos.apodo), **datos.model_dump())
    db.add(j)
    db.flush()
    return j


def buscar_personaje(db: Session, texto: str | None) -> Personaje | None:
    if not texto:
        return None
    slug = slugificar(texto)
    for p in db.scalars(select(Personaje)):
        if slug == p.slug or slug in (slugificar(a) for a in p.alias) or slugificar(p.nombre) == slug:
            return p
    return None


def inscribir(db: Session, torneo_id: int, datos: InscripcionNueva) -> Inscripcion:
    t = cargar_torneo(db, torneo_id)
    if datos.jugador_id is None and datos.nuevo is None:
        raise Invalido("Elige un jugador del catálogo o crea uno nuevo.")
    if len(t.inscripciones) >= t.cupos:
        raise Conflicto(
            f"El torneo ya tiene los {t.cupos} cupos ocupados. Aumenta los cupos para inscribir más."
        )
    if t.etapas and t.etapas[0].generada:
        raise Conflicto(
            "La primera etapa ya está generada. Bórrala o regenérala después de inscribir.", {"aviso": True}
        )
    jugador = db.get(Jugador, datos.jugador_id) if datos.jugador_id else crear_jugador(db, datos.nuevo)  # type: ignore[arg-type]
    if jugador is None:
        raise NoEncontrado("Jugador")
    if any(i.jugador_id == jugador.id for i in t.inscripciones):
        raise Conflicto(f"{jugador.apodo} ya está inscrito.")
    maximo = max((i.semilla or 0 for i in t.inscripciones), default=0)
    insc = Inscripcion(
        torneo_id=t.id,
        jugador_id=jugador.id,
        personaje_id=datos.personaje_id or jugador.personaje_id,
        semilla=maximo + 1,
    )
    db.add(insc)
    tocar(db, t.id)
    db.flush()
    return insc


def inscribir_lote(db: Session, torneo_id: int, texto: str) -> dict[str, Any]:
    """Cada línea: «Apodo» o «Apodo, Personaje». Reutiliza jugadores existentes por apodo."""
    creados: list[str] = []
    inscritos: list[str] = []
    omitidos: list[str] = []
    for linea in texto.splitlines():
        linea = re.sub(r"^\s*(\d+[.)-]|[-*•])\s*", "", linea).strip()
        if not linea:
            continue
        partes = [x.strip() for x in re.split(r"[,;\t]| - ", linea, maxsplit=1)]
        apodo = partes[0][:60]
        personaje = buscar_personaje(db, partes[1] if len(partes) > 1 else None)
        jugador = db.scalar(select(Jugador).where(func.lower(Jugador.apodo) == apodo.lower()))
        if jugador is None:
            jugador = crear_jugador(
                db, JugadorNuevo(apodo=apodo, personaje_id=personaje.id if personaje else None)
            )
            creados.append(apodo)
        try:
            inscribir(
                db,
                torneo_id,
                InscripcionNueva(jugador_id=jugador.id, personaje_id=personaje.id if personaje else None),
            )
            inscritos.append(apodo)
        except Conflicto as e:
            omitidos.append(f"{apodo}: {e.mensaje}")
    return {"inscritos": inscritos, "creados": creados, "omitidos": omitidos}


def ordenar_semillas(db: Session, torneo_id: int, ids: list[int]) -> None:
    t = cargar_torneo(db, torneo_id)
    actuales = {i.id: i for i in t.inscripciones}
    if sorted(ids) != sorted(actuales):
        raise Invalido("La lista debe tener exactamente a todos los inscritos.")
    for n, i in enumerate(ids, start=1):
        actuales[i].semilla = n
    tocar(db, t.id)


def mezclar_semillas(db: Session, torneo_id: int) -> None:
    t = cargar_torneo(db, torneo_id)
    ids = [i.id for i in t.inscripciones]
    random.SystemRandom().shuffle(ids)
    ordenar_semillas(db, torneo_id, ids)


def desinscribir(db: Session, inscripcion_id: int) -> int:
    i = db.get(Inscripcion, inscripcion_id)
    if i is None:
        raise NoEncontrado("Inscripción")
    t = cargar_torneo(db, i.torneo_id)
    if t.etapas and t.etapas[0].generada:
        raise Conflicto(
            "La primera etapa ya está generada. Marca al jugador como retirado (sus partidos pasan a W.O.) "
            "o borra la estructura de la etapa."
        )
    db.delete(i)
    tocar(db, t.id)
    db.flush()
    for n, x in enumerate(
        orden_inscripciones([x for x in t.inscripciones if x.id != inscripcion_id]), start=1
    ):
        x.semilla = n
    return t.id


def fusionar(db: Session, destino_id: int, origen_id: int) -> Jugador:
    if destino_id == origen_id:
        raise Invalido("Elige dos jugadores distintos.")
    destino, origen = db.get(Jugador, destino_id), db.get(Jugador, origen_id)
    if destino is None or origen is None:
        raise NoEncontrado("Jugador")
    torneos_destino = set(
        db.scalars(select(Inscripcion.torneo_id).where(Inscripcion.jugador_id == destino_id))
    )
    for i in db.scalars(select(Inscripcion).where(Inscripcion.jugador_id == origen_id)):
        if i.torneo_id in torneos_destino:
            raise Conflicto(f"Los dos jugadores están inscritos en el mismo torneo (id {i.torneo_id}).")
        i.jugador_id = destino_id
        tocar(db, i.torneo_id)
    destino.foto_id = destino.foto_id or origen.foto_id
    destino.bio = destino.bio or origen.bio
    destino.personaje_id = destino.personaje_id or origen.personaje_id
    db.flush()
    db.delete(origen)
    return destino


def borrar_jugador(db: Session, jugador_id: int) -> None:
    j = db.get(Jugador, jugador_id)
    if j is None:
        raise NoEncontrado("Jugador")
    if db.scalar(select(func.count()).select_from(Inscripcion).where(Inscripcion.jugador_id == jugador_id)):
        raise Conflicto("El jugador participó en torneos. Archívalo en lugar de borrarlo.")
    db.delete(j)


# ── historial público ──────────────────────────────────────────────────────
def _torneos_publicos(db: Session) -> list[Torneo]:
    return list(
        db.scalars(
            select(Torneo)
            .where(Torneo.estado != "borrador")
            .order_by(Torneo.fecha_inicio.desc(), Torneo.id.desc())
        )
    )


def _historial(db: Session) -> list[tuple[Torneo, Any]]:
    salida = []
    for t in _torneos_publicos(db):
        completo = cargar_torneo(db, t.id)
        salida.append((completo, calcular_torneo(completo)))
    return salida


def perfil(db: Session, slug: str) -> PerfilJugador:
    j = db.scalar(select(Jugador).where(Jugador.slug == slug))
    if j is None:
        raise NoEncontrado("Jugador")
    participaciones: list[ParticipacionJugador] = []
    caras: dict[int, list[int]] = defaultdict(lambda: [0, 0])
    rivales: dict[int, Jugador] = {}
    titulos = finales = g = p = 0
    for t, calc in _historial(db):
        insc = next((i for i in t.inscripciones if i.jugador_id == j.id), None)
        if insc is None:
            continue
        por_insc = {i.id: i.jugador for i in t.inscripciones}
        ficha = calc.fichas.get(insc.id)
        if calc.campeon == insc.id:
            titulos += 1
        if insc.id in (calc.campeon, calc.subcampeon):
            finales += 1
        for partido in calc.partidos:
            if partido.estado not in ("jugado", "wo") or insc.id not in (
                partido.a.jugador,
                partido.b.jugador,
            ):
                continue
            rival_insc = partido.b.jugador if partido.a.jugador == insc.id else partido.a.jugador
            rival = por_insc.get(rival_insc or -1)
            if rival is None:
                continue
            rivales[rival.id] = rival
            caras[rival.id][0 if partido.ganador == insc.id else 1] += 1
        if ficha:
            g += ficha.g
            p += ficha.p
        participaciones.append(
            ParticipacionJugador(
                torneo=resumen(db, t, calc),
                personaje=personaje_publico(insc.personaje or j.personaje),
                resultado=ficha.estado if ficha else "Inscrito",
                etapa=ficha.etapa if ficha else "inscrito",
                g=ficha.g if ficha else 0,
                p=ficha.p if ficha else 0,
            )
        )
    if not participaciones:
        raise NoEncontrado("Jugador")
    cara_a_cara = sorted(
        (Cara(rival=jugador_breve(rivales[r]), g=v[0], p=v[1]) for r, v in caras.items()),
        key=lambda c: (-(c.g + c.p), c.rival.nombre.casefold()),
    )
    return PerfilJugador(
        jugador=jugador_breve(j),
        bio=j.bio,
        personaje=personaje_publico(j.personaje),
        titulos=titulos,
        finales=finales,
        g=g,
        p=p,
        participaciones=participaciones,
        cara_a_cara=cara_a_cara,
    )


def salon(db: Session) -> Salon:
    filas: dict[int, dict[str, Any]] = {}
    campeones = []
    for t, calc in _historial(db):
        por_insc = {i.id: i.jugador for i in t.inscripciones}
        if calc.campeon is not None:
            campeones.append(resumen(db, t, calc))
        for i in t.inscripciones:
            fila = filas.setdefault(
                i.jugador_id, {"jugador": i.jugador, "titulos": 0, "finales": 0, "torneos": 0, "g": 0, "p": 0}
            )
            fila["torneos"] += 1
            ficha = calc.fichas.get(i.id)
            if ficha:
                fila["g"] += ficha.g
                fila["p"] += ficha.p
            if calc.campeon == i.id:
                fila["titulos"] += 1
            if i.id in (calc.campeon, calc.subcampeon):
                fila["finales"] += 1
        del por_insc
    ranking = sorted(
        filas.values(),
        key=lambda f: (-f["titulos"], -f["finales"], -f["g"], f["p"], f["jugador"].apodo.casefold()),
    )
    return Salon(
        campeones=campeones,
        ranking=[
            FilaSalon(
                jugador=jugador_breve(f["jugador"]),
                titulos=f["titulos"],
                finales=f["finales"],
                torneos=f["torneos"],
                g=f["g"],
                p=f["p"],
            )
            for f in ranking
            if f["g"] + f["p"] > 0 or f["titulos"]
        ],
    )


def uso_personaje(db: Session, personaje_id: int) -> int:
    return (
        db.scalar(
            select(func.count()).select_from(Inscripcion).where(Inscripcion.personaje_id == personaje_id)
        )
        or 0
    ) + (
        db.scalar(select(func.count()).select_from(Jugador).where(Jugador.personaje_id == personaje_id)) or 0
    )


def etapas_de(db: Session, torneo_id: int) -> list[Etapa]:
    return list(db.scalars(select(Etapa).where(Etapa.torneo_id == torneo_id).order_by(Etapa.orden)))
