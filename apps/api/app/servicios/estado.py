"""Convierte un torneo de la base de datos en la entrada del motor y en el estado público."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import media
from ..db import ahora
from ..esquemas import (
    EstadoPublico,
    Imagen,
    JugadorBreve,
    Participante,
    PersonajePublico,
    Secciones,
    Textos,
    TorneoPublico,
    TorneoResumen,
)
from ..modelos import Inscripcion, Jugador, Personaje, Torneo
from ..motor import (
    NOMBRE_TIPO,
    EntradaEtapa,
    EntradaGrupo,
    EntradaJugador,
    EntradaPartido,
    EntradaTorneo,
    calcular,
)
from ..motor.salida import Calculo
from .comun import cargar_torneo, sitio, tono_de


def orden_inscripciones(insc: list[Inscripcion]) -> list[Inscripcion]:
    return sorted(insc, key=lambda i: (i.semilla is None, i.semilla or 0, i.jugador.apodo.casefold(), i.id))


def entrada(t: Torneo) -> EntradaTorneo:
    jugadores = [
        EntradaJugador(i.id, i.jugador.apodo, i.semilla, i.retirado)
        for i in orden_inscripciones(t.inscripciones)
    ]
    etapas = []
    for e in t.etapas:
        etapas.append(
            EntradaEtapa(
                id=e.id,
                orden=e.orden,
                tipo=e.tipo,
                nombre=e.nombre,
                config=e.config or {},
                generada=e.generada,
                grupos=[EntradaGrupo(g.id, g.nombre, g.orden, list(g.miembros)) for g in e.grupos],
                partidos=[
                    EntradaPartido(
                        id=p.id,
                        clave=p.clave,
                        llave=p.llave,
                        ronda=p.ronda,
                        orden=p.orden,
                        fuente_a=p.fuente_a,
                        fuente_b=p.fuente_b,
                        mejor_de=p.mejor_de,
                        grupo_id=p.grupo_id,
                        puntos_a=p.puntos_a,
                        puntos_b=p.puntos_b,
                        wo=p.wo,
                        reg_a=p.reg_a,
                        reg_b=p.reg_b,
                        fecha=p.fecha,
                        en_vivo=p.en_vivo,
                        condicion=p.condicion,
                        notas=p.notas,
                    )
                    for p in e.partidos
                ],
            )
        )
    return EntradaTorneo(t.estado, t.fecha_inicio, jugadores, etapas, cupos=t.cupos)


def calcular_torneo(t: Torneo, momento: datetime | None = None) -> Calculo:
    return calcular(entrada(t), momento or ahora())


def version(t: Torneo) -> str:
    return f"{t.id}-{int(t.actualizado.timestamp() * 1000)}"


def personaje_publico(p: Personaje | None) -> PersonajePublico | None:
    if p is None:
        return None
    img = media.imagen(p.media)
    return PersonajePublico(id=p.id, slug=p.slug, nombre=p.nombre, imagen=Imagen(**img) if img else None)


def foto_de(j: Jugador) -> Imagen | None:
    if not j.mostrar_foto:
        return None
    img = media.imagen(j.foto)
    return Imagen(**img) if img else None


def jugador_breve(j: Jugador) -> JugadorBreve:
    return JugadorBreve(id=j.id, slug=j.slug, nombre=j.apodo, foto=foto_de(j), tono=tono_de(j.id, j.tono))


def participante(i: Inscripcion) -> Participante:
    j = i.jugador
    return Participante(
        id=i.id,
        jugador_id=j.id,
        slug=j.slug,
        nombre=j.apodo,
        bio=j.bio,
        foto=foto_de(j),
        personaje=personaje_publico(i.personaje or j.personaje),
        tono=tono_de(j.id, j.tono),
        semilla=i.semilla,
        retirado=i.retirado,
    )


def torneo_publico(t: Torneo) -> TorneoPublico:
    img = media.imagen(t.portada)
    return TorneoPublico(
        id=t.id,
        slug=t.slug,
        titulo=t.titulo,
        kicker=t.kicker,
        subtitulo=t.subtitulo,
        estado=t.estado,  # type: ignore[arg-type]
        es_actual=t.es_actual,
        fecha_inicio=t.fecha_inicio,
        zona_horaria=t.zona_horaria,
        lugar=t.lugar,
        cupos=t.cupos,
        inscripcion_url=t.inscripcion_url,
        portada=Imagen(**img) if img else None,
        textos=Textos.model_validate(t.textos or {}),
        secciones=Secciones.model_validate(t.secciones or {}),
        reglas=list(t.reglas or []),
        descripciones={e.id: e.descripcion for e in t.etapas if e.descripcion},
    )


def estado_publico(db: Session, torneo_id: int, vista_previa: bool = False) -> EstadoPublico:
    t = cargar_torneo(db, torneo_id)
    calc = calcular_torneo(t)
    return EstadoPublico(
        **calc.model_dump(),
        torneo=torneo_publico(t),
        participantes=[participante(i) for i in orden_inscripciones(t.inscripciones)],
        version=version(t),
        actualizado=t.actualizado,
        sitio=sitio(db),
        vista_previa=vista_previa,
    )


def formato_texto(t: Torneo) -> str:
    if not t.etapas:
        return "Formato por definir"
    return " + ".join(NOMBRE_TIPO.get(e.tipo, e.tipo) for e in t.etapas)


def resumen(db: Session, t: Torneo, calc: Calculo | None = None) -> TorneoResumen:
    img = media.imagen(t.portada)
    campeon = sub = None
    if t.estado != "borrador" and t.etapas:
        calc = calc or calcular_torneo(cargar_torneo(db, t.id))
        por_insc = {i.id: i.jugador for i in t.inscripciones}
        if calc.campeon in por_insc:
            campeon = jugador_breve(por_insc[calc.campeon])
        if calc.subcampeon in por_insc:
            sub = jugador_breve(por_insc[calc.subcampeon])
    return TorneoResumen(
        id=t.id,
        slug=t.slug,
        titulo=t.titulo,
        kicker=t.kicker,
        subtitulo=t.subtitulo,
        estado=t.estado,  # type: ignore[arg-type]
        es_actual=t.es_actual,
        fecha_inicio=t.fecha_inicio,
        zona_horaria=t.zona_horaria,
        inscritos=len(t.inscripciones),
        cupos=t.cupos,
        portada=Imagen(**img) if img else None,
        formato=formato_texto(t),
        campeon=campeon,
        subcampeon=sub,
    )


def torneo_actual(db: Session) -> Torneo | None:
    return db.scalar(select(Torneo).where(Torneo.es_actual.is_(True), Torneo.estado != "borrador"))
