"""Datos de entrada del motor: una foto en memoria del torneo, sin dependencias de la base de datos.

Cada lado de un partido guarda una *fuente*, que el motor resuelve en cada cálculo:

- ``{"i": 12}``: la inscripción 12.
- ``{"s": 3}``: la semilla 3 de la etapa (en la primera etapa, el tercer inscrito por semilla;
  en las siguientes, el tercer clasificado de la etapa anterior).
- ``{"gp": [1, 2]}``: el 2.º del grupo de índice 1 de la etapa anterior.
- ``{"g": "W1-3"}`` / ``{"p": "W1-3"}``: el ganador o el perdedor del partido con esa clave.
- ``{"bye": True}``: pase directo.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

Fuente = dict[str, Any]

TIPOS_ETAPA = ("grupos", "liga", "eliminacion", "doble", "suizo")


@dataclass
class EntradaJugador:
    id: int
    nombre: str
    semilla: int | None = None
    retirado: bool = False


@dataclass
class EntradaGrupo:
    id: int
    nombre: str
    orden: int
    miembros: list[Fuente]


@dataclass
class EntradaPartido:
    id: int
    clave: str
    llave: str
    ronda: int
    orden: int
    fuente_a: Fuente
    fuente_b: Fuente
    mejor_de: int
    grupo_id: int | None = None
    puntos_a: int | None = None
    puntos_b: int | None = None
    wo: str | None = None
    reg_a: int | None = None
    reg_b: int | None = None
    fecha: datetime | None = None
    en_vivo: bool = False
    condicion: dict[str, Any] | None = None
    notas: str | None = None

    @property
    def tiene_resultado(self) -> bool:
        return self.wo in ("a", "b") or (self.puntos_a is not None and self.puntos_b is not None)


@dataclass
class EntradaEtapa:
    id: int
    orden: int
    tipo: str
    nombre: str
    config: dict[str, Any]
    generada: bool = False
    grupos: list[EntradaGrupo] = field(default_factory=list)
    partidos: list[EntradaPartido] = field(default_factory=list)


@dataclass
class EntradaTorneo:
    estado: str
    fecha_inicio: datetime | None
    jugadores: list[EntradaJugador]
    etapas: list[EntradaEtapa]
    cupos: int = 16


@dataclass
class PartidoNuevo:
    """Partido generado por el motor, listo para guardarse."""

    clave: str
    llave: str
    ronda: int
    orden: int
    fuente_a: Fuente
    fuente_b: Fuente
    mejor_de: int
    grupo: int | None = None
    condicion: dict[str, Any] | None = None
