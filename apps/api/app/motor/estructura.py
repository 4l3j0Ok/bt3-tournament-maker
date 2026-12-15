"""Arma la estructura de una etapa (grupos y partidos) a partir de su tipo y configuración."""

from __future__ import annotations

import random
from dataclasses import dataclass, field

from . import generar as g
from .salida import Etapa
from .tipos import EntradaEtapa, Fuente, PartidoNuevo


@dataclass
class Estructura:
    grupos: list[tuple[str, list[Fuente]]] = field(default_factory=list)
    partidos: list[PartidoNuevo] = field(default_factory=list)


class ErrorEstructura(ValueError):
    pass


def construir(
    tipo: str,
    cfg: dict,
    *,
    primera: bool,
    inscritos: list[int],
    cantidad: int,
    previo: EntradaEtapa | None = None,
    semilla: int | None = None,
) -> Estructura:
    """Genera grupos y partidos.

    - ``primera``: si es la primera etapa, los entrantes son las inscripciones (``inscritos``, ya
      ordenadas por semilla). Si no, son ``cantidad`` semillas que llegan de la etapa anterior.
    """
    rng = random.Random(semilla)
    n = len(inscritos) if primera else cantidad
    if n < 2:
        raise ErrorEstructura("Hacen falta al menos 2 jugadores para generar la etapa.")
    fijos: list[Fuente] = [{"i": i} for i in inscritos] if primera else [{"s": k} for k in range(1, n + 1)]
    dinamicos: list[Fuente] = [{"s": k} for k in range(1, n + 1)]
    out = Estructura()

    if tipo in ("grupos", "liga"):
        cantidad_grupos = cfg.get("grupos", 1) if tipo == "grupos" else 1
        if cantidad_grupos > n // 2:
            raise ErrorEstructura(
                f"Con {n} jugadores caben como mucho {n // 2} grupos (al menos 2 por grupo)."
            )
        if tipo == "liga":
            repartos = [fijos]
            nombres = ["General"]
        else:
            modo = "aleatorio" if cfg.get("sorteo") == "aleatorio" else "bombos"
            repartos = g.repartir_en_grupos(fijos, cantidad_grupos, modo, semilla)
            nombres = [g.LETRAS[i] if i < len(g.LETRAS) else str(i + 1) for i in range(cantidad_grupos)]
        for i, (nombre, miembros) in enumerate(zip(nombres, repartos, strict=True)):
            out.grupos.append((nombre, miembros))
            out.partidos += g.generar_grupo(i, miembros, cfg, prefijo="J" if tipo == "liga" else "G")
        return out

    if tipo in ("eliminacion", "doble"):
        siembra = cfg.get("siembra", "estandar")
        if siembra == "cruzado":
            if not previo or previo.tipo != "grupos":
                raise ErrorEstructura("El cruce de grupos solo sirve si la etapa anterior es de grupos.")
            primera_ronda = g.primera_ronda_cruzada(len(previo.grupos), previo.config.get("avanzan") or 0)
        else:
            # En la primera etapa se fijan las inscripciones: retirar a alguien no desplaza las semillas.
            fuentes = list(fijos if primera else dinamicos)
            if siembra == "aleatoria":
                rng.shuffle(fuentes)
            primera_ronda = g.primera_ronda_por_semillas(fuentes)
        out.partidos = (
            g.generar_doble(primera_ronda, cfg)
            if tipo == "doble"
            else g.generar_eliminacion(primera_ronda, cfg)
        )
        return out

    if tipo == "suizo":
        return out
    raise ErrorEstructura(f"Tipo de etapa desconocido: {tipo}")


def ronda_suizo(entrada: EntradaEtapa, calculada: Etapa, retirados: set[int]) -> list[PartidoNuevo]:
    """Empareja la siguiente ronda del suizo con la tabla actual."""
    if not calculada.puede_generar_ronda:
        raise ErrorEstructura("Todavía no se puede generar la siguiente ronda.")
    numero = (calculada.rondas_generadas or 0) + 1
    if numero == 1:
        orden = [j for j in calculada.entrantes if j is not None]
    else:
        orden = [f.jugador for f in calculada.tabla]
    orden = [j for j in orden if j not in retirados]
    rivales: dict[int, set[int]] = {}
    con_bye: set[int] = set()
    for p in entrada.partidos:
        a, b = p.fuente_a.get("i"), p.fuente_b.get("i")
        if a is not None and b is not None:
            rivales.setdefault(a, set()).add(b)
            rivales.setdefault(b, set()).add(a)
        elif a is not None and p.fuente_b.get("bye"):
            con_bye.add(a)
    pares, bye = g.emparejar_suizo(orden, rivales, con_bye, primera_ronda=numero == 1)
    mejor_de = entrada.config.get("mejor_de", 3)
    partidos = [
        PartidoNuevo(f"S{numero}-{i + 1}", "S", numero, i + 1, {"i": a}, {"i": b}, mejor_de)
        for i, (a, b) in enumerate(pares)
    ]
    if bye is not None:
        k = len(partidos) + 1
        partidos.append(PartidoNuevo(f"S{numero}-{k}", "S", numero, k, {"i": bye}, {"bye": True}, mejor_de))
    return partidos
