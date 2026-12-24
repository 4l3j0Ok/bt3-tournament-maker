"""Alta, duplicado, torneo actual, estado y exportación de torneos."""

from __future__ import annotations

import secrets
from datetime import datetime
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from ..db import ahora
from ..esquemas import TorneoNuevo
from ..modelos import Etapa, Grupo, Inscripcion, Jugador, Partido, Personaje, Torneo
from ..motor import PLANTILLAS, validar_config
from .comun import Conflicto, Invalido, NoEncontrado, cargar_torneo, slug_unico, tocar
from .estructura import nombre_por_defecto

TRANSICIONES = {
    "borrador": {"inscripciones", "en_curso"},
    "inscripciones": {"borrador", "en_curso"},
    "en_curso": {"inscripciones", "finalizado"},
    "finalizado": {"en_curso"},
}


def crear(db: Session, datos: TorneoNuevo) -> Torneo:
    t = Torneo(
        slug=slug_unico(db, Torneo, datos.slug or datos.titulo),
        titulo=datos.titulo,
        kicker=datos.kicker or "Torneo de Dragon Ball Z",
        subtitulo=datos.subtitulo,
        fecha_inicio=datos.fecha_inicio,
        zona_horaria=datos.zona_horaria,
        lugar=datos.lugar,
        cupos=datos.cupos,
        estado="borrador",
        textos={},
        secciones={},
        reglas=[],
    )
    db.add(t)
    db.flush()
    etapas = [e.model_dump() for e in datos.etapas] if datos.etapas else None
    if etapas is None and datos.plantilla:
        plantilla = PLANTILLAS.get(datos.plantilla)
        if plantilla is None:
            raise Invalido("Plantilla desconocida.")
        etapas = plantilla["etapas"]
    for orden, e in enumerate(etapas or [], start=1):
        try:
            cfg = validar_config(e["tipo"], e.get("config"))
        except ValueError as err:
            raise Invalido(f"Etapa {orden}: {err}") from err
        db.add(
            Etapa(
                torneo_id=t.id,
                orden=orden,
                tipo=e["tipo"],
                nombre=e.get("nombre") or nombre_por_defecto(e["tipo"]),
                descripcion=e.get("descripcion"),
                config=cfg,
            )
        )
    for semilla, jugador_id in enumerate(datos.jugadores, start=1):
        if db.get(Jugador, jugador_id) is None:
            raise Invalido(f"El jugador {jugador_id} no existe.")
        db.add(Inscripcion(torneo_id=t.id, jugador_id=jugador_id, semilla=semilla))
    db.flush()
    return t


def duplicar(db: Session, torneo_id: int, titulo: str | None, con_inscritos: bool) -> Torneo:
    o = cargar_torneo(db, torneo_id)
    nuevo_titulo = titulo or f"{o.titulo} (copia)"
    t = Torneo(
        slug=slug_unico(db, Torneo, nuevo_titulo),
        titulo=nuevo_titulo,
        kicker=o.kicker,
        subtitulo=o.subtitulo,
        estado="borrador",
        fecha_inicio=None,
        zona_horaria=o.zona_horaria,
        lugar=o.lugar,
        latitud=o.latitud,
        longitud=o.longitud,
        cupos=o.cupos,
        inscripcion_url=o.inscripcion_url,
        portada_id=o.portada_id,
        textos=dict(o.textos or {}),
        secciones=dict(o.secciones or {}),
        reglas=list(o.reglas or []),
    )
    db.add(t)
    db.flush()
    for e in o.etapas:
        cfg = dict(e.config or {})
        cfg["semillas_manuales"] = []
        db.add(
            Etapa(
                torneo_id=t.id,
                orden=e.orden,
                tipo=e.tipo,
                nombre=e.nombre,
                descripcion=e.descripcion,
                config=cfg,
            )
        )
    if con_inscritos:
        for i in o.inscripciones:
            db.add(
                Inscripcion(
                    torneo_id=t.id, jugador_id=i.jugador_id, personaje_id=i.personaje_id, semilla=i.semilla
                )
            )
    db.flush()
    return t


def marcar_actual(db: Session, torneo_id: int) -> None:
    t = db.get(Torneo, torneo_id)
    if t is None:
        raise NoEncontrado("Torneo")
    if t.estado == "borrador":
        raise Conflicto(
            "Un borrador no puede ser el torneo actual. Publícalo primero (inscripciones o en curso)."
        )
    anteriores = db.scalars(select(Torneo.id).where(Torneo.es_actual.is_(True))).all()
    db.execute(update(Torneo).where(Torneo.es_actual.is_(True)).values(es_actual=False))
    db.flush()
    t.es_actual = True
    tocar(db, t.id, *anteriores)


def quitar_actual(db: Session, torneo_id: int) -> None:
    t = db.get(Torneo, torneo_id)
    if t is None:
        raise NoEncontrado("Torneo")
    t.es_actual = False
    tocar(db, t.id)


def cambiar_estado(db: Session, torneo_id: int, estado: str) -> Torneo:
    t = cargar_torneo(db, torneo_id)
    if estado == t.estado:
        return t
    if estado not in TRANSICIONES[t.estado]:
        raise Conflicto(f"No se puede pasar de «{t.estado}» a «{estado}».")
    if estado == "en_curso":
        if not t.etapas:
            raise Conflicto("Define al menos una etapa antes de empezar el torneo.")
        if not t.etapas[0].generada:
            raise Conflicto(f"Genera la primera etapa («{t.etapas[0].nombre}») antes de empezar.")
    if estado == "borrador" and t.es_actual:
        t.es_actual = False
    t.estado = estado
    tocar(db, t.id)
    return t


def token_vista_previa(db: Session, torneo_id: int) -> str:
    t = db.get(Torneo, torneo_id)
    if t is None:
        raise NoEncontrado("Torneo")
    t.vista_previa = secrets.token_urlsafe(18)
    return t.vista_previa


# ── exportación / importación ──────────────────────────────────────────────
def _fecha(valor: datetime | None) -> str | None:
    return valor.isoformat() if valor else None


def exportar(db: Session, torneo_id: int) -> dict[str, Any]:
    t = cargar_torneo(db, torneo_id)
    jugadores = {i.jugador.id: i.jugador for i in t.inscripciones}
    return {
        "formato": "torneo-bt3",
        "version": 1,
        "exportado": ahora().isoformat(),
        "torneo": {
            "slug": t.slug,
            "titulo": t.titulo,
            "kicker": t.kicker,
            "subtitulo": t.subtitulo,
            "estado": t.estado,
            "fecha_inicio": _fecha(t.fecha_inicio),
            "zona_horaria": t.zona_horaria,
            "lugar": t.lugar,
            "latitud": t.latitud,
            "longitud": t.longitud,
            "cupos": t.cupos,
            "inscripcion_url": t.inscripcion_url,
            "textos": t.textos,
            "secciones": t.secciones,
            "reglas": t.reglas,
        },
        "jugadores": [
            {"ref": j.id, "slug": j.slug, "apodo": j.apodo, "bio": j.bio} for j in jugadores.values()
        ],
        "inscripciones": [
            {
                "ref": i.id,
                "jugador": i.jugador_id,
                "personaje": i.personaje.slug if i.personaje else None,
                "semilla": i.semilla,
                "retirado": i.retirado,
                "nota": i.nota,
            }
            for i in t.inscripciones
        ],
        "etapas": [
            {
                "orden": e.orden,
                "tipo": e.tipo,
                "nombre": e.nombre,
                "descripcion": e.descripcion,
                "config": e.config,
                "generada": e.generada,
                "semilla_sorteo": e.semilla_sorteo,
                "grupos": [
                    {"ref": g.id, "nombre": g.nombre, "orden": g.orden, "miembros": g.miembros}
                    for g in e.grupos
                ],
                "partidos": [
                    {
                        "grupo": p.grupo_id,
                        "clave": p.clave,
                        "llave": p.llave,
                        "ronda": p.ronda,
                        "orden": p.orden,
                        "fuente_a": p.fuente_a,
                        "fuente_b": p.fuente_b,
                        "condicion": p.condicion,
                        "mejor_de": p.mejor_de,
                        "puntos_a": p.puntos_a,
                        "puntos_b": p.puntos_b,
                        "wo": p.wo,
                        "reg_a": p.reg_a,
                        "reg_b": p.reg_b,
                        "fecha": _fecha(p.fecha),
                        "notas": p.notas,
                    }
                    for p in sorted(e.partidos, key=lambda p: (p.llave, p.ronda, p.orden))
                ],
            }
            for e in t.etapas
        ],
    }


def importar(db: Session, datos: dict[str, Any]) -> Torneo:
    """Importa un torneo exportado. Reutiliza jugadores con el mismo slug y crea los que falten."""
    if datos.get("formato") != "torneo-bt3":
        raise Invalido("El archivo no es una exportación de torneo-bt3.")
    info = datos["torneo"]
    t = Torneo(
        slug=slug_unico(db, Torneo, info.get("slug") or info["titulo"]),
        titulo=info["titulo"],
        kicker=info.get("kicker") or "Torneo de Dragon Ball Z",
        subtitulo=info.get("subtitulo"),
        estado="borrador",
        fecha_inicio=datetime.fromisoformat(info["fecha_inicio"]) if info.get("fecha_inicio") else None,
        zona_horaria=info.get("zona_horaria") or "America/Argentina/Buenos_Aires",
        lugar=info.get("lugar"),
        latitud=info.get("latitud"),
        longitud=info.get("longitud"),
        cupos=info.get("cupos") or 16,
        inscripcion_url=info.get("inscripcion_url"),
        textos=info.get("textos") or {},
        secciones=info.get("secciones") or {},
        reglas=info.get("reglas") or [],
    )
    db.add(t)
    db.flush()
    jug_ref: dict[int, int] = {}
    for j in datos.get("jugadores", []):
        existente = db.scalar(select(Jugador).where(Jugador.slug == j["slug"]))
        if existente is None:
            existente = Jugador(slug=slug_unico(db, Jugador, j["slug"]), apodo=j["apodo"], bio=j.get("bio"))
            db.add(existente)
            db.flush()
        jug_ref[j["ref"]] = existente.id
    personajes = {p.slug: p.id for p in db.scalars(select(Personaje))}
    insc_ref: dict[int, int] = {}
    for i in datos.get("inscripciones", []):
        nueva = Inscripcion(
            torneo_id=t.id,
            jugador_id=jug_ref[i["jugador"]],
            personaje_id=personajes.get(i.get("personaje") or ""),
            semilla=i.get("semilla"),
            retirado=bool(i.get("retirado")),
            nota=i.get("nota"),
        )
        db.add(nueva)
        db.flush()
        insc_ref[i["ref"]] = nueva.id

    def fuente(f: dict[str, Any]) -> dict[str, Any]:
        return {"i": insc_ref[f["i"]]} if "i" in f else dict(f)

    def reg(valor: int | None) -> int | None:
        return insc_ref.get(valor) if valor is not None else None

    for e in datos.get("etapas", []):
        etapa = Etapa(
            torneo_id=t.id,
            orden=e["orden"],
            tipo=e["tipo"],
            nombre=e["nombre"],
            descripcion=e.get("descripcion"),
            config={
                **e.get("config", {}),
                "semillas_manuales": [
                    insc_ref[x] for x in (e.get("config") or {}).get("semillas_manuales", []) if x in insc_ref
                ],
            },
            generada=bool(e.get("generada")),
            semilla_sorteo=e.get("semilla_sorteo"),
        )
        db.add(etapa)
        db.flush()
        grupo_ref: dict[int, int] = {}
        for g in e.get("grupos", []):
            grupo = Grupo(
                etapa_id=etapa.id,
                nombre=g["nombre"],
                orden=g["orden"],
                miembros=[fuente(m) for m in g["miembros"]],
            )
            db.add(grupo)
            db.flush()
            grupo_ref[g["ref"]] = grupo.id
        for p in e.get("partidos", []):
            db.add(
                Partido(
                    etapa_id=etapa.id,
                    grupo_id=grupo_ref.get(p.get("grupo")) if p.get("grupo") else None,
                    clave=p["clave"],
                    llave=p["llave"],
                    ronda=p["ronda"],
                    orden=p["orden"],
                    fuente_a=fuente(p["fuente_a"]),
                    fuente_b=fuente(p["fuente_b"]),
                    condicion=p.get("condicion"),
                    mejor_de=p.get("mejor_de") or 3,
                    puntos_a=p.get("puntos_a"),
                    puntos_b=p.get("puntos_b"),
                    wo=p.get("wo"),
                    reg_a=reg(p.get("reg_a")),
                    reg_b=reg(p.get("reg_b")),
                    fecha=datetime.fromisoformat(p["fecha"]) if p.get("fecha") else None,
                    notas=p.get("notas"),
                )
            )
    db.flush()
    return t
