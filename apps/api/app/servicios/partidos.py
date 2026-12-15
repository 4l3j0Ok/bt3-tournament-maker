"""Carga de resultados, W.O., programación y deshacer."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import ahora
from ..esquemas import PartidoCambio, Resultado
from ..modelos import Auditoria, Etapa, Partido, Torneo
from .comun import Conflicto, Invalido, NoEncontrado, auditar, cargar_torneo, tocar
from .estado import calcular_torneo

CAMPOS_RESULTADO = ("puntos_a", "puntos_b", "wo", "reg_a", "reg_b")


def partido_y_torneo(db: Session, partido_id: int) -> tuple[Partido, Torneo]:
    p = db.get(Partido, partido_id)
    if p is None:
        raise NoEncontrado("Partido")
    etapa = db.get(Etapa, p.etapa_id)
    assert etapa is not None
    return p, cargar_torneo(db, etapa.torneo_id)


def _foto(p: Partido) -> dict[str, Any]:
    return {c: getattr(p, c) for c in CAMPOS_RESULTADO}


def _nombres(t: Torneo) -> dict[int, str]:
    return {i.id: i.jugador.apodo for i in t.inscripciones}


def cargar_resultado(db: Session, admin: Any, partido_id: int, datos: Resultado) -> dict[str, Any]:
    p, t = partido_y_torneo(db, partido_id)
    calc = calcular_torneo(t)
    salida = next(x for x in calc.partidos if x.id == p.id)
    if salida.a.jugador is None or salida.b.jugador is None:
        raise Conflicto("Todavía no se sabe quiénes juegan este partido.")
    if salida.estado == "pendiente":
        raise Conflicto(salida.aviso or "El partido depende de resultados anteriores.")
    if salida.estado in ("bye", "no_necesario"):
        raise Conflicto("Este partido no se juega.")
    necesarios = (p.mejor_de + 1) // 2
    if datos.wo:
        nuevo = {"puntos_a": None, "puntos_b": None, "wo": datos.wo}
    else:
        pa, pb = datos.puntos_a, datos.puntos_b
        if pa is None or pb is None:
            raise Invalido("Indica el puntaje de los dos lados o un W.O.")
        if max(pa, pb) != necesarios or min(pa, pb) >= necesarios:
            raise Invalido(
                f"Al mejor de {p.mejor_de}, el ganador suma {necesarios} y el perdedor menos de {necesarios}."
            )
        nuevo = {"puntos_a": pa, "puntos_b": pb, "wo": None}
    nuevo |= {"reg_a": salida.a.jugador, "reg_b": salida.b.jugador}
    antes = _foto(p)
    invalidos_antes = set(calc.invalidos)
    for campo, valor in nuevo.items():
        setattr(p, campo, valor)
    p.en_vivo = False
    p.actualizado = ahora()
    if p.fecha is None:
        p.fecha = ahora()
    db.flush()
    nombres = _nombres(t)
    a, b = nombres.get(salida.a.jugador, "?"), nombres.get(salida.b.jugador, "?")
    marcador = (
        f"W.O. a favor de {a if datos.wo == 'a' else b}"
        if datos.wo
        else f"{nuevo['puntos_a']}-{nuevo['puntos_b']}"
    )
    auditar(
        db, admin, "resultado", "partido", p.id, f"{salida.titulo}: {a} {marcador} {b}", t.id, antes, _foto(p)
    )
    tocar(db, t.id)
    db.flush()
    despues = calcular_torneo(cargar_torneo(db, t.id))
    nuevos_invalidos = sorted(set(despues.invalidos) - invalidos_antes)
    return {"invalidados": nuevos_invalidos, "campeon": despues.campeon}


def borrar_resultado(db: Session, admin: Any, partido_id: int) -> None:
    p, t = partido_y_torneo(db, partido_id)
    if p.puntos_a is None and not p.wo:
        return
    antes = _foto(p)
    for campo in CAMPOS_RESULTADO:
        setattr(p, campo, None)
    p.actualizado = ahora()
    auditar(
        db,
        admin,
        "resultado_borrado",
        "partido",
        p.id,
        f"Resultado borrado ({p.clave})",
        t.id,
        antes,
        _foto(p),
    )
    tocar(db, t.id)


def cambiar(db: Session, admin: Any, partido_id: int, datos: PartidoCambio) -> Partido:
    p, t = partido_y_torneo(db, partido_id)
    cambios = datos.model_dump(exclude_unset=True)
    if "mejor_de" in cambios:
        if cambios["mejor_de"] % 2 == 0:
            raise Invalido("El «al mejor de» debe ser impar.")
        if p.puntos_a is not None:
            raise Conflicto("No se puede cambiar el «al mejor de» de un partido ya jugado.")
    for campo, valor in cambios.items():
        setattr(p, campo, valor)
    p.actualizado = ahora()
    if "fecha" in cambios:
        auditar(
            db, admin, "programar", "partido", p.id, f"Fecha de {p.clave}: {p.fecha or 'sin fecha'}", t.id
        )
    tocar(db, t.id)
    return p


def programar(db: Session, admin: Any, torneo_id: int, ids: list[int], inicio, intervalo: int) -> int:
    t = cargar_torneo(db, torneo_id)
    validos = {p.id: p for e in t.etapas for p in e.partidos}
    momento = inicio
    n = 0
    for pid in ids:
        p = validos.get(pid)
        if p is None:
            raise Invalido(f"El partido {pid} no pertenece al torneo.")
        p.fecha = momento
        p.actualizado = ahora()
        momento = momento + timedelta(minutes=intervalo)
        n += 1
    auditar(
        db,
        admin,
        "programar",
        "torneo",
        t.id,
        f"Se programaron {n} partidos desde {inicio:%d/%m %H:%M}",
        t.id,
    )
    tocar(db, t.id)
    return n


def deshacer(db: Session, admin: Any, auditoria_id: int) -> str:
    registro = db.get(Auditoria, auditoria_id)
    if registro is None:
        raise NoEncontrado("Registro")
    if registro.deshecho:
        raise Conflicto("Ese cambio ya se deshizo.")
    if registro.accion not in ("resultado", "resultado_borrado") or registro.antes is None:
        raise Conflicto("Solo se pueden deshacer cargas de resultados.")
    p = db.get(Partido, registro.entidad_id)
    if p is None:
        raise Conflicto("El partido ya no existe (se regeneró la etapa).")
    if _foto(p) != (registro.despues or {}):
        raise Conflicto("El partido cambió después de ese registro. Deshaz primero los cambios posteriores.")
    actual = _foto(p)
    for campo, valor in registro.antes.items():
        setattr(p, campo, valor)
    p.actualizado = ahora()
    registro.deshecho = True
    auditar(
        db,
        admin,
        "deshacer",
        "partido",
        p.id,
        f"Deshecho: {registro.resumen}",
        registro.torneo_id,
        actual,
        _foto(p),
    )
    if registro.torneo_id:
        tocar(db, registro.torneo_id)
    return registro.resumen


def ultimos_cambios(db: Session, torneo_id: int | None, limite: int = 100) -> list[Auditoria]:
    consulta = select(Auditoria).order_by(Auditoria.id.desc()).limit(limite)
    if torneo_id is not None:
        consulta = consulta.where(Auditoria.torneo_id == torneo_id)
    return list(db.scalars(consulta))
