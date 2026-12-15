"""Resultado del motor. Es la forma pública que consume el sitio (vía OpenAPI)."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

EstadoPartido = Literal["pendiente", "listo", "jugado", "wo", "bye", "no_necesario", "invalido"]
EstadoEtapa = Literal["pendiente", "en_curso", "completa"]


class Salida(BaseModel):
    """En el esquema de respuesta, los campos con valor por defecto figuran como obligatorios."""

    model_config = ConfigDict(json_schema_serialization_defaults_required=True)


class Lado(Salida):
    jugador: int | None = None
    bye: bool = False
    origen: str | None = None
    semilla: int | None = None
    puntaje: int | None = None
    gano: bool | None = None
    provisional: bool = False


class Partido(Salida):
    id: int
    clave: str
    etapa_id: int
    etapa: str
    llave: str
    ronda: int
    ronda_nombre: str
    titulo: str
    grupo: str | None = None
    a: Lado
    b: Lado
    mejor_de: int
    fecha: datetime | None = None
    estado: EstadoPartido
    en_vivo: bool = False
    ganador: int | None = None
    perdedor: int | None = None
    notas: str | None = None
    aviso: str | None = None


class Fila(Salida):
    jugador: int
    pos: int
    pj: int = 0
    g: int = 0
    p: int = 0
    jf: int = 0
    jc: int = 0
    dif: int = 0
    pts: int = 0
    buchholz: int | None = None
    avanza: bool = False
    forma: list[Literal["G", "P"]] = Field(default_factory=list)


class Grupo(Salida):
    id: int
    nombre: str
    filas: list[Fila]
    partidos: list[int]
    completo: bool
    jugados: int


class Ronda(Salida):
    id: str
    llave: str
    numero: int
    nombre: str
    mejor_de: int
    partidos: list[int]


class Etapa(Salida):
    id: int
    orden: int
    tipo: str
    nombre: str
    estado: EstadoEtapa
    generada: bool
    config: dict
    grupos: list[Grupo] = Field(default_factory=list)
    rondas: list[Ronda] = Field(default_factory=list)
    tabla: list[Fila] = Field(default_factory=list)
    clasificacion: list[int] = Field(default_factory=list)
    entrantes: list[int | None] = Field(default_factory=list)
    entrada_provisional: bool = False
    avanzan: int = 0
    rondas_totales: int | None = None
    rondas_generadas: int | None = None
    puede_generar_ronda: bool = False
    aviso: str | None = None
    jugados: int = 0
    total: int = 0


class Ficha(Salida):
    jugador: int
    etapa: Literal["campeon", "eliminado", "activo", "inscrito", "retirado"]
    estado: str
    g: int = 0
    p: int = 0
    jf: int = 0
    jc: int = 0
    grupo: str | None = None
    pos_grupo: int | None = None
    semilla: int | None = None
    partidos: list[int] = Field(default_factory=list)


class Objetivo(Salida):
    fecha: datetime
    texto: str


class Calculo(Salida):
    etapas: list[Etapa]
    partidos: list[Partido]
    campeon: int | None = None
    subcampeon: int | None = None
    tercero: int | None = None
    fase_texto: str
    jugados: int
    total: int
    proximos: list[int]
    por_programar: list[int]
    recientes: list[int]
    en_vivo: list[int]
    invalidos: list[int]
    objetivo: Objetivo | None = None
    fichas: dict[int, Ficha]
