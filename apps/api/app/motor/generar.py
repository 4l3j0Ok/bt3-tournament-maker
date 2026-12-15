"""Generadores de estructura: qué partidos existen y de dónde sale cada lado."""

from __future__ import annotations

import math
import random
from collections.abc import Sequence

from .tipos import Fuente, PartidoNuevo

BYE: Fuente = {"bye": True}

NOMBRE_POR_CANTIDAD = {
    1: "Final",
    2: "Semifinales",
    4: "Cuartos de final",
    8: "Octavos de final",
    16: "Dieciseisavos de final",
    32: "Treintaidosavos de final",
}
TITULO_POR_CANTIDAD = {
    1: "Final",
    2: "Semifinal",
    4: "Cuartos",
    8: "Octavos",
    16: "Dieciseisavos",
    32: "Treintaidosavos",
}
LETRAS = "ABCDEFGHIJKLMNOP"


def potencia_de_dos(n: int) -> int:
    return 1 << max(1, math.ceil(math.log2(max(n, 2))))


def orden_semillas(tamano: int) -> list[int]:
    """Posición de cada semilla en el cuadro: la 1 arriba, la 2 abajo, y cada cruce suma tamano + 1.

    Para 16: 1-16, 8-9, 5-12, 4-13, 3-14, 6-11, 7-10, 2-15.
    """
    orden = [1, 2]
    while len(orden) < tamano:
        total = len(orden) * 2 + 1
        siguiente: list[int] = []
        for indice, semilla in enumerate(orden):
            rival = total - semilla
            siguiente.extend((semilla, rival) if indice % 2 == 0 else (rival, semilla))
        orden = siguiente
    return orden


def primera_ronda_por_semillas(fuentes: Sequence[Fuente]) -> list[tuple[Fuente, Fuente]]:
    """Arma la primera ronda a partir de entrantes ordenados por semilla. Faltantes = pase directo."""
    tamano = potencia_de_dos(len(fuentes))
    orden = orden_semillas(tamano)
    pares: list[tuple[Fuente, Fuente]] = []
    for i in range(0, tamano, 2):
        x, y = sorted((orden[i], orden[i + 1]))
        fx = fuentes[x - 1] if x <= len(fuentes) else BYE
        fy = fuentes[y - 1] if y <= len(fuentes) else BYE
        pares.append((fx, fy))
    return pares


def primera_ronda_cruzada(grupos: int, avanzan: int) -> list[tuple[Fuente, Fuente]]:
    """1.º A contra 2.º B y 1.º B contra 2.º A, con los primeros de A y B en mitades opuestas."""
    if avanzan != 2 or grupos % 2 or potencia_de_dos(grupos * 2) != grupos * 2:
        raise ValueError(
            "El cruce de grupos necesita 2 clasificados por grupo y una cantidad par de grupos (2, 4, 8 o 16)."
        )
    arriba: list[tuple[Fuente, Fuente]] = []
    abajo: list[tuple[Fuente, Fuente]] = []
    for j in range(0, grupos, 2):
        arriba.append(({"gp": [j, 1]}, {"gp": [j + 1, 2]}))
        abajo.append(({"gp": [j + 1, 1]}, {"gp": [j, 2]}))
    return arriba + abajo


def _mejor_de_ronda(ronda: int, rondas: int, cfg: dict) -> int:
    if ronda == rondas:
        return cfg.get("mejor_de_final") or cfg["mejor_de"]
    if ronda == rondas - 1 and cfg.get("mejor_de_semis"):
        return cfg["mejor_de_semis"]
    return cfg["mejor_de"]


def generar_eliminacion(
    primera: list[tuple[Fuente, Fuente]], cfg: dict, llave: str = "W", final_propia: bool = True
) -> list[PartidoNuevo]:
    tamano = len(primera) * 2
    rondas = int(math.log2(tamano))
    ajustes = cfg if final_propia else {**cfg, "mejor_de_final": cfg["mejor_de"], "mejor_de_semis": None}
    partidos: list[PartidoNuevo] = []
    for i, (a, b) in enumerate(primera):
        partidos.append(
            PartidoNuevo(f"{llave}1-{i + 1}", llave, 1, i + 1, a, b, _mejor_de_ronda(1, rondas, ajustes))
        )
    for ronda in range(2, rondas + 1):
        for i in range(tamano >> ronda):
            partidos.append(
                PartidoNuevo(
                    f"{llave}{ronda}-{i + 1}",
                    llave,
                    ronda,
                    i + 1,
                    {"g": f"{llave}{ronda - 1}-{2 * i + 1}"},
                    {"g": f"{llave}{ronda - 1}-{2 * i + 2}"},
                    _mejor_de_ronda(ronda, rondas, ajustes),
                )
            )
    if final_propia and cfg.get("tercer_puesto") and rondas >= 2:
        partidos.append(
            PartidoNuevo(
                "3P",
                "3P",
                rondas,
                1,
                {"p": f"{llave}{rondas - 1}-1"},
                {"p": f"{llave}{rondas - 1}-2"},
                cfg.get("mejor_de_semis") or cfg["mejor_de"],
            )
        )
    return partidos


def generar_doble(primera: list[tuple[Fuente, Fuente]], cfg: dict) -> list[PartidoNuevo]:
    tamano = len(primera) * 2
    if tamano < 4:
        raise ValueError("La doble eliminación necesita al menos 3 jugadores.")
    k = int(math.log2(tamano))
    partidos = generar_eliminacion(primera, cfg, llave="W", final_propia=False)
    mejor = cfg["mejor_de"]

    def nuevo(clave: str, ronda: int, orden: int, a: Fuente, b: Fuente) -> None:
        partidos.append(PartidoNuevo(clave, "L", ronda, orden, a, b, mejor))

    for i in range(tamano // 4):
        nuevo(f"L1-{i + 1}", 1, i + 1, {"p": f"W1-{2 * i + 1}"}, {"p": f"W1-{2 * i + 2}"})
    ultima = 1
    for r in range(2, k + 1):
        cantidad = tamano >> r
        bajan = list(range(1, cantidad + 1))
        if r % 2 == 0:
            bajan.reverse()
        ronda = 2 * (r - 1)
        for i in range(cantidad):
            nuevo(
                f"L{ronda}-{i + 1}", ronda, i + 1, {"g": f"L{ronda - 1}-{i + 1}"}, {"p": f"W{r}-{bajan[i]}"}
            )
        ultima = ronda
        if r < k:
            ronda += 1
            for i in range(cantidad // 2):
                nuevo(
                    f"L{ronda}-{i + 1}",
                    ronda,
                    i + 1,
                    {"g": f"L{ronda - 1}-{2 * i + 1}"},
                    {"g": f"L{ronda - 1}-{2 * i + 2}"},
                )
            ultima = ronda
    final = cfg.get("mejor_de_final") or mejor
    campeon_w: Fuente = {"g": f"W{k}-1"}
    campeon_l: Fuente = {"g": f"L{ultima}-1"}
    partidos.append(PartidoNuevo("F", "F", 1, 1, campeon_w, campeon_l, final))
    if cfg.get("reinicio", True):
        partidos.append(PartidoNuevo("F2", "F", 2, 1, campeon_w, campeon_l, final, condicion={"gana_b": "F"}))
    return partidos


def jornadas_todos_contra_todos(n: int, ida_vuelta: bool = False) -> list[list[tuple[int, int]]]:
    """Método del círculo. Devuelve jornadas con pares de índices (sin descansos)."""
    if n < 2:
        return []
    lista: list[int | None] = list(range(n))
    if n % 2:
        lista.append(None)
    m = len(lista)
    jornadas: list[list[tuple[int, int]]] = []
    for r in range(m - 1):
        jornada: list[tuple[int, int]] = []
        for i in range(m // 2):
            x, y = lista[i], lista[m - 1 - i]
            if x is None or y is None:
                continue
            if i == 0 and r % 2:
                x, y = y, x
            jornada.append((x, y))
        jornadas.append(jornada)
        lista = [lista[0], lista[-1], *lista[1:-1]]
    if ida_vuelta:
        jornadas += [[(y, x) for x, y in j] for j in jornadas]
    return jornadas


def generar_grupo(
    indice: int, miembros: Sequence[Fuente], cfg: dict, prefijo: str = "G"
) -> list[PartidoNuevo]:
    letra = LETRAS[indice] if indice < len(LETRAS) else str(indice + 1)
    partidos: list[PartidoNuevo] = []
    for numero, jornada in enumerate(
        jornadas_todos_contra_todos(len(miembros), cfg.get("ida_vuelta", False))
    ):
        for orden, (x, y) in enumerate(jornada):
            partidos.append(
                PartidoNuevo(
                    f"{prefijo}{letra}-{numero + 1}-{orden + 1}",
                    "G",
                    numero + 1,
                    orden + 1,
                    miembros[x],
                    miembros[y],
                    cfg["mejor_de"],
                    grupo=indice,
                )
            )
    return partidos


def repartir_en_grupos(
    ordenados: Sequence[Fuente], grupos: int, modo: str, semilla: int | None = None
) -> list[list[Fuente]]:
    """Reparte entrantes ya ordenados por semilla.

    - ``bombos``: en serpiente (1-2-3-4, 4-3-2-1…), los mejores quedan separados.
    - ``aleatorio``: mezcla con una semilla reproducible.
    """
    lista = list(ordenados)
    if modo == "aleatorio":
        random.Random(semilla).shuffle(lista)
    salida: list[list[Fuente]] = [[] for _ in range(grupos)]
    for i, fuente in enumerate(lista):
        vuelta, pos = divmod(i, grupos)
        destino = pos if vuelta % 2 == 0 or modo == "aleatorio" else grupos - 1 - pos
        salida[destino].append(fuente)
    return salida


def emparejar_suizo(
    orden: Sequence[int],
    rivales: dict[int, set[int]],
    con_bye: set[int],
    primera_ronda: bool,
) -> tuple[list[tuple[int, int]], int | None]:
    """Empareja por puntos sin repetir rivales. ``orden`` va del mejor al peor.

    El pase directo va al peor ubicado que todavía no lo recibió. Si no hay forma de evitar
    una revancha, la permite antes que dejar a alguien sin jugar.
    """
    jugadores = list(orden)
    bye: int | None = None
    if len(jugadores) % 2:
        candidatos = [j for j in reversed(jugadores) if j not in con_bye] or list(reversed(jugadores))
        bye = candidatos[0]
        jugadores.remove(bye)
    if primera_ronda:
        mitad = len(jugadores) // 2
        return [(jugadores[i], jugadores[i + mitad]) for i in range(mitad)], bye

    def buscar(pendientes: list[int], permitir_revancha: bool) -> list[tuple[int, int]] | None:
        if not pendientes:
            return []
        primero, resto = pendientes[0], pendientes[1:]
        for i, rival in enumerate(resto):
            if not permitir_revancha and rival in rivales.get(primero, set()):
                continue
            sub = buscar(resto[:i] + resto[i + 1 :], permitir_revancha)
            if sub is not None:
                return [(primero, rival), *sub]
        return None

    pares = buscar(jugadores, False)
    if pares is None:
        pares = buscar(jugadores, True) or []
    return pares, bye


def rondas_suizo(jugadores: int, cfg: dict) -> int:
    return cfg.get("rondas") or max(1, math.ceil(math.log2(max(jugadores, 2))))
