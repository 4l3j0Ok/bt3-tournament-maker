"""Esquemas de entrada y salida de la API."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, field_validator

from .motor.salida import Calculo, Salida

EstadoTorneo = Literal["borrador", "inscripciones", "en_curso", "finalizado"]


# ── público ─────────────────────────────────────────────────────────────────
class Imagen(Salida):
    url: str
    srcset: str
    ancho: int
    alto: int
    miniatura: str


class PersonajePublico(Salida):
    id: int
    slug: str
    nombre: str
    imagen: Imagen | None = None


class Participante(Salida):
    id: int
    jugador_id: int
    slug: str
    nombre: str
    bio: str | None = None
    foto: Imagen | None = None
    personaje: PersonajePublico | None = None
    tono: int
    semilla: int | None = None
    retirado: bool = False


class Textos(Salida):
    model_config = ConfigDict(extra="ignore")
    anuncio: str | None = None
    boton_inscripcion: str = "Inscribirme"
    inscritos_titulo: str = "Inscritos"
    inscritos_intro: str | None = None
    combates_titulo: str = "Combates"
    combates_intro: str | None = None
    formato_titulo: str = "Formato"
    formato_intro: str | None = None
    pie: str = "Es un torneo entre amigos, sin fines de lucro."


class Secciones(Salida):
    model_config = ConfigDict(extra="ignore")
    cuenta_regresiva: bool = True
    inscritos: bool = True
    etapas: bool = True
    combates: bool = True
    formato: bool = True


class EtapaInfo(Salida):
    id: int
    descripcion: str | None = None


class TorneoPublico(Salida):
    id: int
    slug: str
    titulo: str
    kicker: str
    subtitulo: str | None = None
    estado: EstadoTorneo
    es_actual: bool
    fecha_inicio: datetime | None = None
    zona_horaria: str
    lugar: str | None = None
    cupos: int
    inscripcion_url: str | None = None
    portada: Imagen | None = None
    textos: Textos
    secciones: Secciones
    reglas: list[str]
    descripciones: dict[int, str] = Field(default_factory=dict)


class Sitio(Salida):
    model_config = ConfigDict(extra="ignore")
    nombre: str = "Torneo BT3"
    marca: str = "BT3"
    descripcion: str = "Torneos de Dragon Ball Z: Budokai Tenkaichi 3 entre amigos."
    legal: str = (
        "Dragon Ball es propiedad de Bird Studio, Shueisha y Toei Animation. "
        "Imágenes de Dragon Ball: Sparking! Zero © Bandai Namco. Sitio de fans."
    )
    descarga_url: str = ""
    discord_url: str = ""


class EstadoPublico(Calculo):
    torneo: TorneoPublico
    participantes: list[Participante]
    version: str
    actualizado: datetime
    sitio: Sitio
    vista_previa: bool = False


class JugadorBreve(Salida):
    id: int
    slug: str
    nombre: str
    foto: Imagen | None = None
    tono: int


class TorneoResumen(Salida):
    id: int
    slug: str
    titulo: str
    kicker: str
    subtitulo: str | None = None
    estado: EstadoTorneo
    es_actual: bool
    fecha_inicio: datetime | None = None
    zona_horaria: str
    inscritos: int
    cupos: int
    portada: Imagen | None = None
    formato: str
    campeon: JugadorBreve | None = None
    subcampeon: JugadorBreve | None = None


class Version(Salida):
    version: str


class ParticipacionJugador(Salida):
    torneo: TorneoResumen
    personaje: PersonajePublico | None = None
    resultado: str
    etapa: str
    g: int
    p: int


class Cara(Salida):
    rival: JugadorBreve
    g: int
    p: int


class PerfilJugador(Salida):
    jugador: JugadorBreve
    bio: str | None = None
    personaje: PersonajePublico | None = None
    titulos: int
    finales: int
    g: int
    p: int
    participaciones: list[ParticipacionJugador]
    cara_a_cara: list[Cara]


class FilaSalon(Salida):
    jugador: JugadorBreve
    titulos: int
    finales: int
    torneos: int
    g: int
    p: int


class Salon(Salida):
    campeones: list[TorneoResumen]
    ranking: list[FilaSalon]


# ── administración ──────────────────────────────────────────────────────────
class Login(BaseModel):
    usuario: str = Field(max_length=64)
    clave: str = Field(max_length=256)
    codigo: str | None = Field(None, max_length=10)


class Yo(Salida):
    usuario: str
    csrf: str
    totp_activo: bool
    cambio_clave: datetime


class CambioClave(BaseModel):
    actual: str
    nueva: str


class CambioUsuario(BaseModel):
    usuario: str = Field(min_length=3, max_length=64, pattern=r"^[A-Za-z0-9._-]+$")
    clave: str


class CodigoTotp(BaseModel):
    codigo: str


class TotpInicio(Salida):
    secreto: str
    uri: str
    qr_svg: str


class SesionInfo(Salida):
    id: int
    creada: datetime
    ultima: datetime
    expira: datetime
    ip: str | None
    agente: str | None
    actual: bool


def _zona(valor: str | None) -> str | None:
    if valor is None:
        return valor
    try:
        ZoneInfo(valor)
    except (ZoneInfoNotFoundError, ValueError) as e:
        raise ValueError("Zona horaria no válida. Ejemplo: America/Argentina/Buenos_Aires") from e
    return valor


class EtapaNueva(BaseModel):
    tipo: Literal["grupos", "liga", "eliminacion", "doble", "suizo"]
    nombre: str | None = Field(None, max_length=80)
    descripcion: str | None = Field(None, max_length=2000)
    config: dict[str, Any] = Field(default_factory=dict)


class EtapaCambio(BaseModel):
    nombre: str | None = Field(None, max_length=80)
    descripcion: str | None = Field(None, max_length=2000)
    config: dict[str, Any] | None = None


class TorneoNuevo(BaseModel):
    titulo: str = Field(min_length=1, max_length=120)
    kicker: str | None = Field(None, max_length=120)
    subtitulo: str | None = Field(None, max_length=255)
    slug: str | None = Field(None, max_length=80)
    fecha_inicio: datetime | None = None
    zona_horaria: str = "America/Argentina/Buenos_Aires"
    lugar: str | None = Field(None, max_length=160)
    cupos: int = Field(16, ge=2, le=256)
    plantilla: str | None = None
    etapas: list[EtapaNueva] | None = None
    jugadores: list[int] = Field(default_factory=list)

    @field_validator("zona_horaria")
    @classmethod
    def _validar_zona(cls, v: str | None) -> str | None:
        return _zona(v)


class TorneoCambio(BaseModel):
    titulo: str | None = Field(None, min_length=1, max_length=120)
    kicker: str | None = Field(None, max_length=120)
    subtitulo: str | None = Field(None, max_length=255)
    slug: str | None = Field(None, min_length=1, max_length=80, pattern=r"^[a-z0-9-]+$")
    fecha_inicio: datetime | None = None
    zona_horaria: str | None = None
    lugar: str | None = Field(None, max_length=160)
    latitud: float | None = Field(None, ge=-90, le=90, description="Va junto con la longitud.")
    longitud: float | None = Field(None, ge=-180, le=180)
    cupos: int | None = Field(None, ge=2, le=256)
    inscripcion_url: HttpUrl | Literal[""] | None = None
    textos: dict[str, Any] | None = None
    secciones: dict[str, Any] | None = None
    reglas: list[str] | None = None

    @field_validator("zona_horaria")
    @classmethod
    def _validar_zona(cls, v: str | None) -> str | None:
        return _zona(v)


class CambioEstado(BaseModel):
    estado: EstadoTorneo


class Duplicar(BaseModel):
    titulo: str | None = None
    con_inscritos: bool = True


class JugadorNuevo(BaseModel):
    apodo: str = Field(min_length=1, max_length=60)
    nombre_real: str | None = Field(None, max_length=120)
    bio: str | None = Field(None, max_length=600)
    contacto: str | None = Field(None, max_length=120)
    personaje_id: int | None = None
    mostrar_foto: bool = True
    tono: int | None = Field(None, ge=0, le=359)


class JugadorCambio(BaseModel):
    apodo: str | None = Field(None, min_length=1, max_length=60)
    nombre_real: str | None = Field(None, max_length=120)
    bio: str | None = Field(None, max_length=600)
    contacto: str | None = Field(None, max_length=120)
    personaje_id: int | None = None
    mostrar_foto: bool | None = None
    tono: int | None = Field(None, ge=0, le=359)
    archivado: bool | None = None
    slug: str | None = Field(None, min_length=1, max_length=80, pattern=r"^[a-z0-9-]+$")


class Fusionar(BaseModel):
    otro_id: int


class InscripcionNueva(BaseModel):
    jugador_id: int | None = None
    nuevo: JugadorNuevo | None = None
    personaje_id: int | None = None


class InscripcionCambio(BaseModel):
    personaje_id: int | None = None
    retirado: bool | None = None
    nota: str | None = Field(None, max_length=255)


class Lote(BaseModel):
    texto: str = Field(max_length=20_000)


class Orden(BaseModel):
    ids: list[int]


class PersonajeNuevo(BaseModel):
    nombre: str = Field(min_length=1, max_length=80)
    alias: list[str] = Field(default_factory=list)


class PersonajeCambio(BaseModel):
    nombre: str | None = Field(None, min_length=1, max_length=80)
    alias: list[str] | None = None
    activo: bool | None = None


class GrupoManual(BaseModel):
    nombre: str = Field(min_length=1, max_length=40)
    miembros: list[int]


class Grupos(BaseModel):
    grupos: list[GrupoManual]
    forzar: bool = False


class Generar(BaseModel):
    semilla: int | None = None
    forzar: bool = False


class Resultado(BaseModel):
    puntos_a: int | None = Field(None, ge=0, le=99)
    puntos_b: int | None = Field(None, ge=0, le=99)
    wo: Literal["a", "b"] | None = None


class PartidoCambio(BaseModel):
    model_config = ConfigDict(extra="forbid")
    fecha: datetime | None = None
    en_vivo: bool | None = None
    notas: str | None = Field(None, max_length=255)
    mejor_de: int | None = Field(None, ge=1, le=15)


class Programar(BaseModel):
    partidos: list[int]
    inicio: datetime
    intervalo_min: int = Field(30, ge=0, le=24 * 60)


class SitioCambio(BaseModel):
    nombre: str | None = Field(None, max_length=60)
    marca: str | None = Field(None, max_length=12)
    descripcion: str | None = Field(None, max_length=300)
    legal: str | None = Field(None, max_length=600)
    descarga_url: str | None = Field(None, max_length=500, pattern=r"^(https?://\S+)?$")
    discord_url: str | None = Field(None, max_length=500, pattern=r"^(https?://\S+)?$")


# ── respuestas del panel ────────────────────────────────────────────────────
class JugadorAdmin(Salida):
    id: int
    slug: str
    apodo: str
    nombre_real: str | None = None
    bio: str | None = None
    contacto: str | None = None
    foto: Imagen | None = None
    mostrar_foto: bool
    tono: int | None = None
    tono_efectivo: int
    personaje: PersonajePublico | None = None
    archivado: bool
    torneos: int = 0
    creado: datetime


class PersonajeAdmin(PersonajePublico):
    alias: list[str]
    activo: bool
    usos: int = 0


class InscripcionAdmin(Salida):
    id: int
    jugador: JugadorAdmin
    personaje: PersonajePublico | None = None
    semilla: int | None = None
    retirado: bool
    nota: str | None = None


class GrupoAdmin(Salida):
    id: int
    nombre: str
    orden: int
    miembros: list[dict[str, Any]]


class EtapaAdmin(Salida):
    id: int
    orden: int
    tipo: str
    nombre: str
    descripcion: str | None = None
    config: dict[str, Any]
    generada: bool
    semilla_sorteo: int | None = None
    grupos: list[GrupoAdmin]
    resultados: int


class TorneoAdmin(Salida):
    id: int
    slug: str
    titulo: str
    kicker: str
    subtitulo: str | None = None
    estado: EstadoTorneo
    es_actual: bool
    fecha_inicio: datetime | None = None
    zona_horaria: str
    lugar: str | None = None
    latitud: float | None = None
    longitud: float | None = None
    cupos: int
    inscripcion_url: str | None = None
    portada: Imagen | None = None
    textos: Textos
    secciones: Secciones
    reglas: list[str]
    vista_previa: str | None = None
    creado: datetime
    actualizado: datetime
    etapas: list[EtapaAdmin]
    inscripciones: list[InscripcionAdmin]
    calculo: EstadoPublico


class TorneoFila(TorneoResumen):
    actualizado: datetime
    jugados: int
    total: int
    etapas: int


class AuditoriaFila(Salida):
    id: int
    cuando: datetime
    usuario: str | None = None
    accion: str
    entidad: str
    entidad_id: int | None = None
    torneo_id: int | None = None
    resumen: str
    deshecho: bool
    deshacible: bool


class Respaldo(Salida):
    nombre: str
    bytes: int
    creado: datetime


class Plantilla(Salida):
    id: str
    nombre: str
    descripcion: str
    etapas: list[dict[str, Any]]


class ResultadoCarga(Salida):
    invalidados: list[int]
    campeon: int | None = None


class Generado(Salida):
    partidos: int
    grupos: int
    avisos: list[str]
    semilla: int


class Panel(Salida):
    actual: TorneoResumen | None = None
    calculo: EstadoPublico | None = None
    torneos: int
    jugadores: int
    borradores: int
    ultimos: list[AuditoriaFila]


class Mensaje(Salida):
    texto: str


class LoteResultado(Salida):
    inscritos: list[str]
    creados: list[str]
    omitidos: list[str]


# ── invitaciones ────────────────────────────────────────────────────────────
EstadoInvitacion = Literal["pendiente", "aceptada", "rechazada", "vencida", "revocada"]
Respuesta = Literal["pendiente", "aceptada", "rechazada"]


class InvitacionNueva(BaseModel):
    destinatario: str = Field(min_length=1, max_length=60)
    jugador_id: int | None = Field(
        None, description="Jugador del catálogo al que se invita. Si no se indica, se busca por apodo."
    )
    organizador: str = Field(min_length=1, max_length=60)
    dias_validez: int | None = Field(None, ge=1, le=365, description="Vacío = no vence.")


class InvitacionLote(BaseModel):
    destinatarios: list[str] = Field(min_length=1, max_length=60)
    organizador: str = Field(min_length=1, max_length=60)
    dias_validez: int | None = Field(None, ge=1, le=365)


class InvitacionCambio(BaseModel):
    organizador: str | None = Field(None, min_length=1, max_length=60)
    destinatario: str | None = Field(None, min_length=1, max_length=60)
    activa: bool | None = None
    expira: datetime | None = None


class InvitacionAdmin(Salida):
    id: int
    torneo_id: int
    token: str
    destinatario: str
    jugador_id: int | None = None
    organizador: str
    url: str | None = None
    imagen: str | None = None
    estado: EstadoInvitacion
    creada: datetime
    creada_por: str | None = None
    expira: datetime | None = None
    respondida: datetime | None = None
    motivo: str | None = None
    inscripcion_id: int | None = None
    apodo: str | None = None
    personaje: str | None = None
    quitado: bool = False
    visitas: int
    ultima_visita: datetime | None = None


class ListaInvitaciones(Salida):
    invitaciones: list[InvitacionAdmin]
    organizador_sugerido: str
    base_publica: str | None = None


class LoteInvitaciones(Salida):
    creadas: list[InvitacionAdmin]
    omitidas: list[str]


class InvitacionRechazar(BaseModel):
    motivo: str | None = Field(None, max_length=200)


class InvitacionTorneo(Salida):
    titulo: str
    kicker: str
    subtitulo: str | None = None
    slug: str
    estado: EstadoTorneo
    es_actual: bool
    publico: bool
    fecha_inicio: datetime | None = None
    zona_horaria: str
    lugar: str | None = None
    latitud: float | None = None
    longitud: float | None = None
    cupos: int
    inscritos: int
    portada: Imagen | None = None
    formato: list[str]


class MiInscripcion(Salida):
    apodo: str
    personaje: PersonajePublico | None = None


class InvitacionPublica(Salida):
    token: str
    destinatario: str
    organizador: str
    respuesta: Respuesta
    apodo_fijo: str | None = Field(
        None, description="Apodo del jugador del catálogo al que se invitó: no se puede cambiar."
    )
    cierre: str | None = Field(None, description="Por qué ya no se puede confirmar, si es el caso.")
    personajes: list[PersonajePublico]
    inscripcion: MiInscripcion | None = None
    imagen: str | None = None
    base_publica: str | None = None
    expira: datetime | None = None
    marca: str
    legal: str
    torneo: InvitacionTorneo
