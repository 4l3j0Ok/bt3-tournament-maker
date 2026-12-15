from collections import Counter

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from pydantic import ValidationError

from app.motor.formatos import validar_config

from .armador import Armador


def nombres(n: int) -> list[str]:
    return [f"J{i:02d}" for i in range(1, n + 1)]


def derrotas(calc, etapa_id: int) -> Counter:
    return Counter(p.perdedor for p in calc.partidos if p.etapa_id == etapa_id and p.perdedor)


@settings(max_examples=40, deadline=None)
@given(st.integers(min_value=2, max_value=40), st.booleans())
def test_eliminacion_cualquier_tamano(n, tercer_puesto):
    arm = Armador(nombres(n))
    etapa = arm.etapa("eliminacion", {"tercer_puesto": tercer_puesto})
    calc = arm.jugar_todo(etapa)
    salida = calc.etapas[0]
    assert salida.estado == "completa"
    assert calc.campeon == 1, "gana la mejor semilla si siempre gana la mejor semilla"
    jugados = [p for p in calc.partidos if p.estado == "jugado" and p.llave == "W"]
    assert len(jugados) == n - 1
    perdidas = Counter(p.perdedor for p in jugados)
    assert all(v == 1 for v in perdidas.values())
    assert len(salida.clasificacion) == n
    if tercer_puesto and n >= 4:
        assert calc.tercero == 3


@settings(max_examples=30, deadline=None)
@given(st.integers(min_value=3, max_value=33), st.booleans(), st.integers(min_value=0, max_value=10_000))
def test_doble_eliminacion(n, reinicio, azar):
    import random

    rng = random.Random(azar)
    arm = Armador(nombres(n))
    etapa = arm.etapa("doble", {"reinicio": reinicio})
    calc = arm.jugar_todo(etapa, ganador=lambda p: rng.random() < 0.5)
    salida = calc.etapas[0]
    assert salida.estado == "completa", [p.estado for p in calc.partidos]
    assert calc.campeon is not None and calc.subcampeon is not None
    perdidas = derrotas(calc, etapa.id)
    assert perdidas[calc.campeon] <= 1
    eliminados = [j for j, v in perdidas.items() if j != calc.campeon]
    assert all(v == 2 for j, v in perdidas.items() if j not in (calc.campeon, calc.subcampeon))
    assert len(eliminados) == n - 1


def test_doble_reinicio_solo_si_gana_el_de_perdedores():
    arm = Armador(nombres(4))
    etapa = arm.etapa("doble", {"reinicio": True})
    calc = arm.jugar_todo(
        etapa, ganador=lambda p: p.clave != "F" if p.llave == "F" else (p.a.jugador or 0) < (p.b.jugador or 0)
    )
    estados = {p.clave: p.estado for p in calc.partidos}
    assert estados["F"] == "jugado" and estados["F2"] == "jugado"

    arm = Armador(nombres(4))
    etapa = arm.etapa("doble", {"reinicio": True})
    calc = arm.jugar_todo(etapa)
    estados = {p.clave: p.estado for p in calc.partidos}
    assert estados["F2"] == "no_necesario"
    assert calc.campeon == 1


@settings(max_examples=25, deadline=None)
@given(st.integers(min_value=2, max_value=24))
def test_suizo_sin_revanchas(n):
    arm = Armador(nombres(n))
    etapa = arm.etapa("suizo", {})
    total = arm.calcular().etapas[0].rondas_totales
    for _ in range(total):
        arm.ronda_suizo(etapa)
        arm.jugar_todo(etapa)
    calc = arm.calcular()
    assert calc.etapas[0].estado == "completa"
    cruces = [frozenset((p.a.jugador, p.b.jugador)) for p in calc.partidos if p.estado == "jugado"]
    if n >= 2 * total:  # con margen suficiente, nunca debería repetir rival
        assert len(cruces) == len(set(cruces))
    byes = Counter(p.a.jugador for p in calc.partidos if p.estado == "bye")
    if n > total:
        assert all(v == 1 for v in byes.values())
    assert calc.campeon == calc.etapas[0].tabla[0].jugador


def test_liga_ida_y_vuelta():
    arm = Armador(nombres(5))
    etapa = arm.etapa("liga", {"ida_vuelta": True})
    assert len(etapa.partidos) == 5 * 4
    calc = arm.jugar_todo(etapa)
    tabla = calc.etapas[0].tabla
    assert [f.jugador for f in tabla] == [1, 2, 3, 4, 5]
    assert tabla[0].pts == 8 * 3
    assert calc.campeon == 1 and calc.subcampeon == 2 and calc.tercero == 3


def test_grupos_con_cruce_y_avance_provisional():
    arm = Armador(nombres(8))
    grupos = arm.etapa("grupos", {"grupos": 2, "avanzan": 2})
    llaves = arm.etapa("eliminacion", {"siembra": "cruzado"})
    calc = arm.calcular()
    assert calc.etapas[1].entrantes == [None] * 4
    primero = next(p for p in calc.partidos if p.clave == "W1-1")
    assert primero.a.origen == "1.º Grupo A" and primero.b.origen == "2.º Grupo B"

    arm.cargar(grupos, grupos.partidos[0].clave, 2, 0)
    calc = arm.calcular()
    assert calc.etapas[1].entrada_provisional
    primero = next(p for p in calc.partidos if p.clave == "W1-1")
    assert primero.estado == "pendiente" and primero.a.provisional

    calc = arm.jugar_todo(grupos)
    assert calc.etapas[0].estado == "completa"
    primero = next(p for p in calc.partidos if p.clave == "W1-1")
    assert primero.estado == "listo" and not primero.a.provisional
    calc = arm.jugar_todo(llaves)
    assert calc.campeon is not None
    eliminados = [f for f in calc.fichas.values() if f.estado.startswith("Eliminado en")]
    assert len(eliminados) == 4


def test_retiro_da_wo_y_el_resultado_de_otro_cruce_se_invalida():
    arm = Armador(nombres(4))
    etapa = arm.etapa("eliminacion", {})
    arm.cargar(etapa, "W1-1", 2, 0)
    arm.cargar(etapa, "W1-2", 2, 1)
    arm.cargar(etapa, "W2-1", 2, 0)
    calc = arm.calcular()
    assert calc.campeon == 1

    # Se corrige un resultado anterior: la final guardada pasa a ser de otro cruce.
    p = next(x for x in etapa.partidos if x.clave == "W1-1")
    p.puntos_a, p.puntos_b = 0, 2
    calc = arm.calcular()
    final = next(x for x in calc.partidos if x.clave == "W2-1")
    assert final.estado == "invalido" and calc.campeon is None
    assert final.id in calc.invalidos

    arm = Armador(nombres(4))
    etapa = arm.etapa("eliminacion", {})
    arm.jugadores[3].retirado = True
    calc = arm.calcular()
    w11 = next(x for x in calc.partidos if x.clave == "W1-1")
    assert w11.estado == "wo" and w11.ganador == 1
    assert calc.fichas[4].etapa == "retirado"


def test_pases_directos_en_cuadro_impar():
    arm = Armador(nombres(5))
    arm.etapa("eliminacion", {})
    calc = arm.calcular()
    byes = [p for p in calc.partidos if p.estado == "bye"]
    assert {p.ganador for p in byes} == {1, 2, 3}
    listos = [p for p in calc.partidos if p.estado == "listo"]
    # 4-5 juegan la primera ronda; 2 y 3 pasaron directo y ya pueden jugar su cruce.
    assert sorted(frozenset((p.a.jugador, p.b.jugador)) for p in listos) == sorted(
        [frozenset((4, 5)), frozenset((2, 3))]
    )


def _liga_con(resultados: dict, n: int, desempate: list[str]):
    arm = Armador(nombres(n))
    etapa = arm.etapa("liga", {"desempate": desempate})
    for p in etapa.partidos:
        a, b = p.fuente_a["i"], p.fuente_b["i"]
        ganador, gw, gl = resultados[frozenset((a, b))]
        p.puntos_a, p.puntos_b = (gw, gl) if ganador == a else (gl, gw)
    return arm.calcular().etapas[0].tabla


def test_desempate_enfrentamiento_directo():
    # 1 y 2 empatan en 6 puntos: 1 tiene mejor diferencia, pero 2 le ganó el cruce directo.
    resultados = {
        frozenset((1, 2)): (2, 2, 1),
        frozenset((1, 3)): (1, 2, 0),
        frozenset((1, 4)): (1, 2, 0),
        frozenset((2, 3)): (3, 2, 1),
        frozenset((2, 4)): (2, 2, 1),
        frozenset((3, 4)): (4, 2, 1),
    }
    por_diferencia = _liga_con(resultados, 4, ["pts", "dif", "jf"])
    assert [f.jugador for f in por_diferencia][:2] == [1, 2]
    por_cruce = _liga_con(resultados, 4, ["pts", "h2h", "dif"])
    assert [f.jugador for f in por_cruce][:2] == [2, 1]


def test_ciclo_de_tres_lo_decide_la_diferencia():
    resultados = {frozenset((1, 2)): (1, 2, 0), frozenset((2, 3)): (2, 2, 1), frozenset((1, 3)): (3, 2, 1)}
    tabla = _liga_con(resultados, 3, ["pts", "h2h", "dif"])
    assert [f.jugador for f in tabla] == [1, 3, 2]
    assert all(f.pts == 3 for f in tabla)


def test_config_valida():
    assert validar_config("eliminacion", {})["mejor_de_final"] == 5
    with pytest.raises(ValidationError):
        validar_config("eliminacion", {"mejor_de": 2})
    with pytest.raises(ValidationError):
        validar_config("grupos", {"campo_inventado": 1})
