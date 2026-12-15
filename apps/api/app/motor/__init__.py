"""Motor de formatos del torneo: genera estructuras y calcula el estado. No toca la base de datos."""

from .calcular import calcular
from .formatos import NOMBRE_TIPO, PLANTILLAS, validar_config
from .tipos import (
    EntradaEtapa,
    EntradaGrupo,
    EntradaJugador,
    EntradaPartido,
    EntradaTorneo,
    PartidoNuevo,
)

__all__ = [
    "NOMBRE_TIPO",
    "PLANTILLAS",
    "EntradaEtapa",
    "EntradaGrupo",
    "EntradaJugador",
    "EntradaPartido",
    "EntradaTorneo",
    "PartidoNuevo",
    "calcular",
    "validar_config",
]
