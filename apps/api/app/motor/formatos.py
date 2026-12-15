"""Configuración validada de cada tipo de etapa y plantillas de formato."""

from __future__ import annotations

from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, field_validator

Criterio = Literal["pts", "dif", "jf", "g", "h2h", "buchholz"]

NOMBRE_TIPO = {
    "grupos": "Fase de grupos",
    "liga": "Liga",
    "eliminacion": "Eliminación directa",
    "doble": "Doble eliminación",
    "suizo": "Sistema suizo",
}


def _impar(valor: int) -> int:
    if valor % 2 == 0:
        raise ValueError("Debe ser impar: al mejor de 1, 3, 5, 7…")
    return valor


MejorDe = Annotated[int, Field(ge=1, le=15)]


class _Base(BaseModel):
    model_config = ConfigDict(extra="forbid")
    semillas_manuales: list[int] = Field(
        default_factory=list,
        description="Inscripciones en orden de semilla. Si se completa, reemplaza la clasificación de la etapa anterior.",
    )


class ConfigTodosContraTodos(_Base):
    mejor_de: MejorDe = 3
    puntos_victoria: int = Field(3, ge=0, le=10)
    puntos_derrota: int = Field(0, ge=0, le=10)
    ida_vuelta: bool = False
    desempate: list[Criterio] = Field(default_factory=lambda: ["pts", "dif", "jf"])
    avanzan: int = Field(0, ge=0, le=64, description="Cuántos pasan a la siguiente etapa. 0 = todos.")

    @field_validator("mejor_de")
    @classmethod
    def _impar_mejor_de(cls, v: int) -> int:
        return _impar(v)


class ConfigGrupos(ConfigTodosContraTodos):
    tipo: Literal["grupos"] = "grupos"
    grupos: int = Field(4, ge=1, le=16)
    avanzan: int = Field(2, ge=0, le=32, description="Cuántos pasan por grupo. 0 = todos.")
    sorteo: Literal["aleatorio", "bombos", "manual"] = "bombos"


class ConfigLiga(ConfigTodosContraTodos):
    tipo: Literal["liga"] = "liga"


class ConfigEliminacion(_Base):
    tipo: Literal["eliminacion"] = "eliminacion"
    mejor_de: MejorDe = 3
    mejor_de_semis: MejorDe | None = None
    mejor_de_final: MejorDe = 5
    tercer_puesto: bool = False
    siembra: Literal["estandar", "cruzado", "aleatoria"] = "estandar"
    avanzan: int = Field(0, ge=0, le=64)

    @field_validator("mejor_de", "mejor_de_final", "mejor_de_semis")
    @classmethod
    def _impares(cls, v: int | None) -> int | None:
        return v if v is None else _impar(v)


class ConfigDoble(_Base):
    tipo: Literal["doble"] = "doble"
    mejor_de: MejorDe = 3
    mejor_de_final: MejorDe = 5
    reinicio: bool = Field(True, description="Si gana el que viene de perdedores, se juega otra gran final.")
    siembra: Literal["estandar", "aleatoria"] = "estandar"
    avanzan: int = Field(0, ge=0, le=64)

    @field_validator("mejor_de", "mejor_de_final")
    @classmethod
    def _impares(cls, v: int) -> int:
        return _impar(v)


class ConfigSuizo(_Base):
    tipo: Literal["suizo"] = "suizo"
    rondas: int | None = Field(
        None, ge=1, le=20, description="Vacío = log2 de los jugadores, redondeado arriba."
    )
    mejor_de: MejorDe = 3
    puntos_victoria: int = Field(3, ge=0, le=10)
    puntos_derrota: int = Field(0, ge=0, le=10)
    puntos_bye: int = Field(3, ge=0, le=10)
    desempate: list[Criterio] = Field(default_factory=lambda: ["pts", "buchholz", "dif", "jf"])
    avanzan: int = Field(0, ge=0, le=64)

    @field_validator("mejor_de")
    @classmethod
    def _impar_mejor_de(cls, v: int) -> int:
        return _impar(v)


ConfigEtapa = Annotated[
    ConfigGrupos | ConfigLiga | ConfigEliminacion | ConfigDoble | ConfigSuizo,
    Field(discriminator="tipo"),
]
_adaptador: TypeAdapter[Any] = TypeAdapter(ConfigEtapa)


def validar_config(tipo: str, config: dict[str, Any] | None) -> dict[str, Any]:
    """Valida y completa con valores por defecto. Lanza ``pydantic.ValidationError``."""
    datos = dict(config or {})
    datos["tipo"] = tipo
    modelo = _adaptador.validate_python(datos)
    salida = modelo.model_dump()
    salida.pop("tipo", None)
    return salida


PLANTILLAS: dict[str, dict[str, Any]] = {
    "grupos_llaves": {
        "nombre": "Grupos + llaves",
        "descripcion": "Todos contra todos en grupos y los clasificados a eliminación directa.",
        "etapas": [
            {"tipo": "grupos", "nombre": "Fase de grupos", "config": {"grupos": 4, "avanzan": 2}},
            {"tipo": "eliminacion", "nombre": "Llaves", "config": {}},
        ],
    },
    "eliminacion": {
        "nombre": "Eliminación directa",
        "descripcion": "Un cuadro: quien pierde, queda afuera. Admite cualquier cantidad con pases directos.",
        "etapas": [{"tipo": "eliminacion", "nombre": "Llaves", "config": {"tercer_puesto": True}}],
    },
    "doble": {
        "nombre": "Doble eliminación",
        "descripcion": "Hay que perder dos veces para quedar afuera. Cuadro de ganadores y de perdedores.",
        "etapas": [{"tipo": "doble", "nombre": "Doble eliminación", "config": {}}],
    },
    "liga": {
        "nombre": "Liga",
        "descripcion": "Todos contra todos. Gana quien más puntos suma.",
        "etapas": [{"tipo": "liga", "nombre": "Liga", "config": {}}],
    },
    "suizo_llaves": {
        "nombre": "Suizo + llaves",
        "descripcion": "Rondas emparejadas por puntos y los mejores a eliminación directa.",
        "etapas": [
            {"tipo": "suizo", "nombre": "Fase suiza", "config": {"avanzan": 8}},
            {"tipo": "eliminacion", "nombre": "Llaves", "config": {}},
        ],
    },
}
