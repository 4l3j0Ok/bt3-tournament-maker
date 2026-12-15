"""Prueba de oro: el motor nuevo reproduce lo que calculaba el motor de TypeScript con el YAML de ejemplo."""

import json
from pathlib import Path

import yaml

from app.motor.generar import orden_semillas

from .armador import Armador

DATOS = Path(__file__).parent / "datos"
YAML = Path(__file__).parents[1] / "app" / "semillas" / "ejemplo.yaml"
LLAVES = {"octavos": 1, "cuartos": 2, "semifinal": 3}


def _armar():
    datos = yaml.safe_load(YAML.read_text())
    slugs = [p["id"] for p in datos["participantes"]]
    arm = Armador(slugs)
    id_de = {s: arm.id_de(s) for s in slugs}
    grupos = arm.etapa("grupos", {"grupos": 4, "avanzan": 0, "mejor_de": 3})
    for g, definicion in zip(grupos.grupos, datos["grupos"], strict=True):
        g.nombre = definicion["nombre"]
        g.miembros = [{"i": id_de[s]} for s in definicion["participantes"]]
    # Rehace los partidos de cada grupo con los miembros del YAML.
    from app.motor.generar import generar_grupo

    grupos.partidos = []
    for i, g in enumerate(grupos.grupos):
        for p in generar_grupo(i, g.miembros, grupos.config):
            grupos.partidos.append(arm._partido(grupos, p))
    for r in datos["resultadosGrupos"]:
        a, b = id_de[r["a"]], id_de[r["b"]]
        p = next(x for x in grupos.partidos if {x.fuente_a["i"], x.fuente_b["i"]} == {a, b})
        if "puntaje" in r:
            pa, pb = r["puntaje"]
            p.puntos_a, p.puntos_b = (pa, pb) if p.fuente_a["i"] == a else (pb, pa)
    llaves = arm.etapa("eliminacion", {"mejor_de": 3, "mejor_de_final": 5})
    for clave, r in datos["llaves"].items():
        if "puntaje" not in r:
            continue
        nombre, _, num = clave.partition("-")
        nueva = "W4-1" if clave == "final" else f"W{LLAVES[nombre]}-{num}"
        p = next(x for x in llaves.partidos if x.clave == nueva)
        p.puntos_a, p.puntos_b = r["puntaje"]
    return arm, {v: k for k, v in id_de.items()}


def test_orden_de_semillas_igual_al_cuadro_anterior():
    orden = orden_semillas(16)
    pares = [tuple(sorted(orden[i : i + 2])) for i in range(0, 16, 2)]
    assert pares == [(1, 16), (8, 9), (5, 12), (4, 13), (3, 14), (6, 11), (7, 10), (2, 15)]


def test_reproduce_motor_typescript():
    oro = json.loads((DATOS / "oro.json").read_text())
    arm, slug = _armar()
    calc = arm.calcular()
    grupos, llaves = calc.etapas

    for esperado, obtenido in zip(oro["grupos"], grupos.grupos, strict=True):
        assert obtenido.nombre == esperado["nombre"]
        assert obtenido.completo == esperado["completo"]
        filas = [
            {
                "id": slug[f.jugador],
                "pos": f.pos,
                "pj": f.pj,
                "g": f.g,
                "p": f.p,
                "jf": f.jf,
                "jc": f.jc,
                "dj": f.dif,
                "pts": f.pts,
            }
            for f in obtenido.filas
        ]
        assert filas == esperado["filas"]

    assert [slug.get(j) if j else None for j in llaves.entrantes] == oro["semillas"]

    por_id = {p.id: p for p in calc.partidos}
    claves = {"octavos": 1, "cuartos": 2, "semifinal": 3, "final": 4}
    for ronda in oro["rondas"]:
        numero = claves[ronda["id"]]
        nuestra = next(r for r in llaves.rondas if r.llave == "W" and r.numero == numero)
        for esperado, pid in zip(ronda["partidos"], nuestra.partidos, strict=True):
            p = por_id[pid]
            obtenido = {
                "a": slug.get(p.a.jugador),
                "b": slug.get(p.b.jugador),
                "sa": p.a.semilla if p.a.jugador else None,
                "sb": p.b.semilla if p.b.jugador else None,
                "pa": p.a.puntaje,
                "pb": p.b.puntaje,
                "ganador": slug.get(p.ganador),
                "mejorDe": p.mejor_de,
            }
            esperado = {k: esperado[k] for k in obtenido}
            assert obtenido == esperado, (ronda["id"], pid)

    assert calc.campeon == oro["campeon"]
    assert calc.jugados == oro["jugados"]
    assert calc.total == oro["totalPartidos"]
    for sid, ficha in oro["fichas"].items():
        f = calc.fichas[arm.id_de(sid)]
        assert (f.g, f.p) == (ficha["g"], ficha["p"]), sid
        assert f.pos_grupo == ficha["posGrupo"], sid
        assert f.semilla == ficha["semilla"], sid
