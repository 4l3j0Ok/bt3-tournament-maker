"""Genera y modifica la estructura de las etapas en la base de datos."""

from __future__ import annotations

import secrets
from typing import Any

from sqlalchemy.orm import Session

from ..modelos import Etapa, Grupo, Partido, Torneo
from ..motor import NOMBRE_TIPO, validar_config
from ..motor.estructura import ErrorEstructura, construir, ronda_suizo
from ..motor.generar import generar_grupo
from ..motor.tipos import PartidoNuevo
from .comun import Conflicto, Invalido, cargar_torneo, tocar
from .estado import calcular_torneo, entrada, orden_inscripciones

CLAVES_ESTRUCTURALES = {"grupos", "sorteo", "ida_vuelta", "siembra", "tercer_puesto", "reinicio", "rondas"}


def con_resultados(etapa: Etapa) -> int:
    return sum(1 for p in etapa.partidos if p.wo or p.puntos_a is not None)


def etapa_anterior(t: Torneo, etapa: Etapa) -> Etapa | None:
    previas = [e for e in t.etapas if e.orden < etapa.orden]
    return previas[-1] if previas else None


def _vaciar(db: Session, etapa: Etapa) -> None:
    for p in list(etapa.partidos):
        db.delete(p)
    for g in list(etapa.grupos):
        db.delete(g)
    etapa.partidos.clear()
    etapa.grupos.clear()
    db.flush()


def _guardar_partidos(db: Session, etapa: Etapa, nuevos: list[PartidoNuevo], grupos: list[Grupo]) -> None:
    for p in nuevos:
        partido = Partido(
            etapa_id=etapa.id,
            grupo_id=grupos[p.grupo].id if p.grupo is not None else None,
            clave=p.clave,
            llave=p.llave,
            ronda=p.ronda,
            orden=p.orden,
            fuente_a=p.fuente_a,
            fuente_b=p.fuente_b,
            condicion=p.condicion,
            mejor_de=p.mejor_de,
        )
        db.add(partido)
        etapa.partidos.append(partido)


def generar(db: Session, torneo_id: int, etapa_id: int, semilla: int | None, forzar: bool) -> dict[str, Any]:
    t = cargar_torneo(db, torneo_id)
    etapa = next((e for e in t.etapas if e.id == etapa_id), None)
    if etapa is None:
        raise Invalido("La etapa no pertenece al torneo.")
    cargados = con_resultados(etapa)
    if cargados and not forzar:
        raise Conflicto(
            f"La etapa ya tiene {cargados} resultado(s). Si la regeneras, se borran.",
            {"resultados": cargados, "requiere_forzar": True},
        )
    previo = etapa_anterior(t, etapa)
    cfg = validar_config(etapa.tipo, etapa.config)
    if previo is None:
        activos = [i for i in orden_inscripciones(t.inscripciones) if not i.retirado]
        inscritos = [i.id for i in activos]
        cantidad = len(inscritos)
    else:
        if not previo.generada:
            raise Conflicto(f"Primero genera la etapa anterior («{previo.nombre}»).")
        calc = calcular_torneo(t)
        salida_previa = next(e for e in calc.etapas if e.id == previo.id)
        inscritos, cantidad = [], salida_previa.avanzan
    semilla = semilla if semilla is not None else secrets.randbelow(1_000_000)
    entrada_previa = None
    if previo is not None:
        entrada_previa = next(e for e in entrada(t).etapas if e.id == previo.id)
    try:
        estructura = construir(
            etapa.tipo,
            cfg,
            primera=previo is None,
            inscritos=inscritos,
            cantidad=cantidad,
            previo=entrada_previa,
            semilla=semilla,
        )
    except ErrorEstructura as e:
        raise Invalido(str(e)) from e

    _vaciar(db, etapa)
    grupos: list[Grupo] = []
    for i, (nombre, miembros) in enumerate(estructura.grupos):
        g = Grupo(etapa_id=etapa.id, nombre=nombre, orden=i, miembros=miembros)
        db.add(g)
        etapa.grupos.append(g)
        grupos.append(g)
    db.flush()
    _guardar_partidos(db, etapa, estructura.partidos, grupos)
    etapa.config = cfg
    etapa.generada = True
    etapa.semilla_sorteo = semilla
    db.flush()

    avisos: list[str] = []
    if etapa.tipo == "suizo":
        t = cargar_torneo(db, torneo_id)
        etapa = next(e for e in t.etapas if e.id == etapa_id)
        calc = calcular_torneo(t)
        salida = next(e for e in calc.etapas if e.id == etapa.id)
        if salida.puede_generar_ronda:
            _ronda_suizo(db, t, etapa)
        else:
            avisos.append("La primera ronda se empareja cuando termine la etapa anterior.")
    siguientes = [e for e in t.etapas if e.orden > etapa.orden and e.generada]
    if siguientes:
        avisos.append(
            f"«{siguientes[0].nombre}» ya estaba generada: revisa si hace falta regenerarla con los nuevos clasificados."
        )
    tocar(db, t.id)
    return {
        "partidos": len(estructura.partidos),
        "grupos": len(estructura.grupos),
        "avisos": avisos,
        "semilla": semilla,
    }


def _ronda_suizo(db: Session, t: Torneo, etapa: Etapa) -> int:
    calc = calcular_torneo(t)
    salida = next(e for e in calc.etapas if e.id == etapa.id)
    datos = next(e for e in entrada(t).etapas if e.id == etapa.id)
    retirados = {i.id for i in t.inscripciones if i.retirado}
    try:
        nuevos = ronda_suizo(datos, salida, retirados)
    except ErrorEstructura as e:
        raise Conflicto(str(e)) from e
    _guardar_partidos(db, etapa, nuevos, [])
    db.flush()
    return len(nuevos)


def siguiente_ronda_suizo(db: Session, torneo_id: int, etapa_id: int) -> int:
    t = cargar_torneo(db, torneo_id)
    etapa = next((e for e in t.etapas if e.id == etapa_id), None)
    if etapa is None or etapa.tipo != "suizo":
        raise Invalido("La etapa no es de sistema suizo.")
    n = _ronda_suizo(db, t, etapa)
    tocar(db, t.id)
    return n


def borrar_estructura(db: Session, etapa: Etapa, forzar: bool) -> None:
    cargados = con_resultados(etapa)
    if cargados and not forzar:
        raise Conflicto(
            f"La etapa tiene {cargados} resultado(s).", {"resultados": cargados, "requiere_forzar": True}
        )
    _vaciar(db, etapa)
    etapa.generada = False
    tocar(db, etapa.torneo_id)


def grupos_manuales(db: Session, torneo_id: int, etapa_id: int, definicion: list[dict], forzar: bool) -> None:
    """Reemplaza el reparto de grupos (arrastrar y soltar) y rehace sus partidos."""
    t = cargar_torneo(db, torneo_id)
    etapa = next((e for e in t.etapas if e.id == etapa_id), None)
    if etapa is None or etapa.tipo not in ("grupos", "liga"):
        raise Invalido("La etapa no es de grupos.")
    if not etapa.generada:
        raise Conflicto("Genera la etapa antes de ajustar los grupos.")
    cargados = con_resultados(etapa)
    if cargados and not forzar:
        raise Conflicto(
            f"La etapa tiene {cargados} resultado(s). Mover jugadores entre grupos los borra.",
            {"resultados": cargados, "requiere_forzar": True},
        )
    primera = etapa_anterior(t, etapa) is None
    clave = "i" if primera else "s"
    actuales = sorted(f[clave] for g in etapa.grupos for f in g.miembros if clave in f)
    nuevos = sorted(m for g in definicion for m in g["miembros"])
    if actuales != nuevos:
        raise Invalido("Cada jugador debe quedar exactamente en un grupo.")
    if any(len(g["miembros"]) < 2 for g in definicion):
        raise Invalido("Cada grupo necesita al menos 2 jugadores.")
    cfg = validar_config(etapa.tipo, etapa.config)
    _vaciar(db, etapa)
    grupos: list[Grupo] = []
    todos: list[PartidoNuevo] = []
    for i, g in enumerate(definicion):
        miembros = [{clave: m} for m in g["miembros"]]
        grupo = Grupo(etapa_id=etapa.id, nombre=g["nombre"], orden=i, miembros=miembros)
        db.add(grupo)
        etapa.grupos.append(grupo)
        grupos.append(grupo)
        todos += generar_grupo(i, miembros, cfg, prefijo="J" if etapa.tipo == "liga" else "G")
    db.flush()
    _guardar_partidos(db, etapa, todos, grupos)
    if etapa.tipo == "grupos":
        etapa.config = {**cfg, "grupos": len(definicion)}
    tocar(db, t.id)


def cambiar_config(etapa: Etapa, nueva: dict[str, Any]) -> tuple[dict[str, Any], bool]:
    """Valida la configuración. Aplica el «al mejor de» a los partidos sin jugar y avisa si hay que regenerar."""
    cfg = validar_config(etapa.tipo, nueva)
    anterior = etapa.config or {}
    regenerar = etapa.generada and any(anterior.get(k) != cfg.get(k) for k in CLAVES_ESTRUCTURALES)
    if etapa.generada:
        for p in etapa.partidos:
            if p.puntos_a is not None or p.wo:
                continue
            if p.llave in ("W", "F") and etapa.tipo in ("eliminacion", "doble"):
                es_final = p.llave == "F" or p.ronda == max(x.ronda for x in etapa.partidos if x.llave == "W")
                if es_final and etapa.tipo == "eliminacion" or p.llave == "F":
                    p.mejor_de = cfg.get("mejor_de_final") or cfg["mejor_de"]
                    continue
                if etapa.tipo == "eliminacion" and cfg.get("mejor_de_semis"):
                    rondas = max(x.ronda for x in etapa.partidos if x.llave == "W")
                    if p.ronda == rondas - 1:
                        p.mejor_de = cfg["mejor_de_semis"]
                        continue
            p.mejor_de = cfg["mejor_de"]
    etapa.config = cfg
    return cfg, regenerar


def nombre_por_defecto(tipo: str) -> str:
    return {"eliminacion": "Llaves"}.get(tipo, NOMBRE_TIPO.get(tipo, tipo))
