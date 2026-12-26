"""Tablas de la base de datos."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, ForeignKey, Index, String, Text, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base, ahora


class Admin(Base):
    __tablename__ = "admin"
    id: Mapped[int] = mapped_column(primary_key=True)
    usuario: Mapped[str] = mapped_column(String(64), unique=True)
    hash: Mapped[str] = mapped_column(String(255))
    totp_secreto: Mapped[str | None] = mapped_column(String(64))
    totp_activo: Mapped[bool] = mapped_column(default=False)
    creado: Mapped[datetime] = mapped_column(default=ahora)
    cambio_clave: Mapped[datetime] = mapped_column(default=ahora)


class Sesion(Base):
    __tablename__ = "sesion"
    id: Mapped[int] = mapped_column(primary_key=True)
    admin_id: Mapped[int] = mapped_column(ForeignKey("admin.id", ondelete="CASCADE"), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    csrf: Mapped[str] = mapped_column(String(64))
    creada: Mapped[datetime] = mapped_column(default=ahora)
    expira: Mapped[datetime]
    ultima: Mapped[datetime] = mapped_column(default=ahora)
    ip: Mapped[str | None] = mapped_column(String(64))
    agente: Mapped[str | None] = mapped_column(String(255))


class Media(Base):
    __tablename__ = "media"
    id: Mapped[int] = mapped_column(primary_key=True)
    sha256: Mapped[str] = mapped_column(String(64), index=True)
    tipo: Mapped[str] = mapped_column(String(20))
    ancho: Mapped[int]
    alto: Mapped[int]
    variantes: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    nombre_original: Mapped[str | None] = mapped_column(String(255))
    creado: Mapped[datetime] = mapped_column(default=ahora)


class Personaje(Base):
    __tablename__ = "personaje"
    id: Mapped[int] = mapped_column(primary_key=True)
    slug: Mapped[str] = mapped_column(String(80), unique=True)
    nombre: Mapped[str] = mapped_column(String(80))
    alias: Mapped[list[str]] = mapped_column(JSON, default=list)
    media_id: Mapped[int | None] = mapped_column(ForeignKey("media.id", ondelete="SET NULL"))
    activo: Mapped[bool] = mapped_column(default=True)
    media: Mapped[Media | None] = relationship(lazy="joined")


class Jugador(Base):
    __tablename__ = "jugador"
    id: Mapped[int] = mapped_column(primary_key=True)
    slug: Mapped[str] = mapped_column(String(80), unique=True)
    apodo: Mapped[str] = mapped_column(String(60))
    nombre_real: Mapped[str | None] = mapped_column(String(120))
    bio: Mapped[str | None] = mapped_column(Text)
    contacto: Mapped[str | None] = mapped_column(String(120))
    foto_id: Mapped[int | None] = mapped_column(ForeignKey("media.id", ondelete="SET NULL"))
    mostrar_foto: Mapped[bool] = mapped_column(default=True)
    tono: Mapped[int | None]
    personaje_id: Mapped[int | None] = mapped_column(ForeignKey("personaje.id", ondelete="SET NULL"))
    archivado: Mapped[bool] = mapped_column(default=False)
    creado: Mapped[datetime] = mapped_column(default=ahora)
    foto: Mapped[Media | None] = relationship(lazy="joined")
    personaje: Mapped[Personaje | None] = relationship(lazy="joined")


class Torneo(Base):
    __tablename__ = "torneo"
    id: Mapped[int] = mapped_column(primary_key=True)
    slug: Mapped[str] = mapped_column(String(80), unique=True)
    titulo: Mapped[str] = mapped_column(String(120))
    kicker: Mapped[str] = mapped_column(String(120), default="Torneo de Dragon Ball Z")
    subtitulo: Mapped[str | None] = mapped_column(String(255))
    estado: Mapped[str] = mapped_column(String(20), default="borrador")
    es_actual: Mapped[bool] = mapped_column(default=False)
    fecha_inicio: Mapped[datetime | None]
    zona_horaria: Mapped[str] = mapped_column(String(64), default="America/Argentina/Buenos_Aires")
    lugar: Mapped[str | None] = mapped_column(String(160))
    latitud: Mapped[float | None]
    longitud: Mapped[float | None]
    cupos: Mapped[int] = mapped_column(default=16)
    inscripcion_url: Mapped[str | None] = mapped_column(String(500))
    portada_id: Mapped[int | None] = mapped_column(ForeignKey("media.id", ondelete="SET NULL"))
    textos: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    secciones: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    reglas: Mapped[list[str]] = mapped_column(JSON, default=list)
    vista_previa: Mapped[str | None] = mapped_column(String(64))
    creado: Mapped[datetime] = mapped_column(default=ahora)
    actualizado: Mapped[datetime] = mapped_column(default=ahora)
    portada: Mapped[Media | None] = relationship(lazy="joined")
    etapas: Mapped[list[Etapa]] = relationship(
        back_populates="torneo", order_by="Etapa.orden", cascade="all, delete-orphan"
    )
    inscripciones: Mapped[list[Inscripcion]] = relationship(
        back_populates="torneo", cascade="all, delete-orphan"
    )
    invitaciones: Mapped[list[Invitacion]] = relationship(
        back_populates="torneo", order_by="Invitacion.id.desc()", cascade="all, delete-orphan"
    )

    __table_args__ = (
        Index("uq_torneo_actual", "es_actual", unique=True, sqlite_where=text("es_actual = 1")),
    )


class Inscripcion(Base):
    __tablename__ = "inscripcion"
    id: Mapped[int] = mapped_column(primary_key=True)
    torneo_id: Mapped[int] = mapped_column(ForeignKey("torneo.id", ondelete="CASCADE"), index=True)
    jugador_id: Mapped[int] = mapped_column(ForeignKey("jugador.id", ondelete="RESTRICT"), index=True)
    personaje_id: Mapped[int | None] = mapped_column(ForeignKey("personaje.id", ondelete="SET NULL"))
    semilla: Mapped[int | None]
    retirado: Mapped[bool] = mapped_column(default=False)
    nota: Mapped[str | None] = mapped_column(String(255))
    creado: Mapped[datetime] = mapped_column(default=ahora)
    torneo: Mapped[Torneo] = relationship(back_populates="inscripciones")
    jugador: Mapped[Jugador] = relationship(lazy="joined")
    personaje: Mapped[Personaje | None] = relationship(lazy="joined")

    __table_args__ = (UniqueConstraint("torneo_id", "jugador_id", name="uq_inscripcion"),)


class Solicitud(Base):
    __tablename__ = "solicitud"
    id: Mapped[int] = mapped_column(primary_key=True)
    torneo_id: Mapped[int] = mapped_column(ForeignKey("torneo.id", ondelete="CASCADE"), index=True)
    apodo: Mapped[str] = mapped_column(String(60))
    contacto: Mapped[str] = mapped_column(String(120))
    origen: Mapped[str] = mapped_column(String(600))
    bio: Mapped[str | None] = mapped_column(Text)
    personaje_id: Mapped[int | None] = mapped_column(ForeignKey("personaje.id", ondelete="SET NULL"))
    foto_id: Mapped[int | None] = mapped_column(ForeignKey("media.id", ondelete="SET NULL"))
    estado: Mapped[str] = mapped_column(String(20), default="pendiente")
    creada: Mapped[datetime] = mapped_column(default=ahora)
    personaje: Mapped[Personaje | None] = relationship(lazy="joined")
    foto: Mapped[Media | None] = relationship(lazy="joined")


class Etapa(Base):
    __tablename__ = "etapa"
    id: Mapped[int] = mapped_column(primary_key=True)
    torneo_id: Mapped[int] = mapped_column(ForeignKey("torneo.id", ondelete="CASCADE"), index=True)
    orden: Mapped[int]
    tipo: Mapped[str] = mapped_column(String(20))
    nombre: Mapped[str] = mapped_column(String(80))
    descripcion: Mapped[str | None] = mapped_column(Text)
    config: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    generada: Mapped[bool] = mapped_column(default=False)
    semilla_sorteo: Mapped[int | None]
    torneo: Mapped[Torneo] = relationship(back_populates="etapas")
    grupos: Mapped[list[Grupo]] = relationship(
        back_populates="etapa", order_by="Grupo.orden", cascade="all, delete-orphan"
    )
    partidos: Mapped[list[Partido]] = relationship(back_populates="etapa", cascade="all, delete-orphan")


class Grupo(Base):
    __tablename__ = "grupo"
    id: Mapped[int] = mapped_column(primary_key=True)
    etapa_id: Mapped[int] = mapped_column(ForeignKey("etapa.id", ondelete="CASCADE"), index=True)
    nombre: Mapped[str] = mapped_column(String(40))
    orden: Mapped[int]
    miembros: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    etapa: Mapped[Etapa] = relationship(back_populates="grupos")


class Partido(Base):
    __tablename__ = "partido"
    id: Mapped[int] = mapped_column(primary_key=True)
    etapa_id: Mapped[int] = mapped_column(ForeignKey("etapa.id", ondelete="CASCADE"), index=True)
    grupo_id: Mapped[int | None] = mapped_column(ForeignKey("grupo.id", ondelete="CASCADE"))
    clave: Mapped[str] = mapped_column(String(20))
    llave: Mapped[str] = mapped_column(String(4))
    ronda: Mapped[int]
    orden: Mapped[int]
    fuente_a: Mapped[dict[str, Any]] = mapped_column(JSON)
    fuente_b: Mapped[dict[str, Any]] = mapped_column(JSON)
    condicion: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    mejor_de: Mapped[int] = mapped_column(default=3)
    puntos_a: Mapped[int | None]
    puntos_b: Mapped[int | None]
    wo: Mapped[str | None] = mapped_column(String(1))
    reg_a: Mapped[int | None]
    reg_b: Mapped[int | None]
    fecha: Mapped[datetime | None]
    en_vivo: Mapped[bool] = mapped_column(default=False)
    notas: Mapped[str | None] = mapped_column(String(255))
    actualizado: Mapped[datetime] = mapped_column(default=ahora)
    etapa: Mapped[Etapa] = relationship(back_populates="partidos")

    __table_args__ = (UniqueConstraint("etapa_id", "clave", name="uq_partido_clave"),)


class Invitacion(Base):
    __tablename__ = "invitacion"
    id: Mapped[int] = mapped_column(primary_key=True)
    torneo_id: Mapped[int] = mapped_column(ForeignKey("torneo.id", ondelete="CASCADE"), index=True)
    token: Mapped[str] = mapped_column(String(24), unique=True)
    destinatario: Mapped[str] = mapped_column(String(60), default="")
    jugador_id: Mapped[int | None] = mapped_column(ForeignKey("jugador.id", ondelete="SET NULL"))
    organizador: Mapped[str] = mapped_column(String(60))
    respuesta: Mapped[str] = mapped_column(String(10), default="pendiente")
    respondida: Mapped[datetime | None]
    motivo: Mapped[str | None] = mapped_column(String(200))
    inscripcion_id: Mapped[int | None] = mapped_column(ForeignKey("inscripcion.id", ondelete="SET NULL"))
    imagen: Mapped[str | None] = mapped_column(String(120))
    creada_por: Mapped[str | None] = mapped_column(String(64))
    creada: Mapped[datetime] = mapped_column(default=ahora)
    expira: Mapped[datetime | None]
    activa: Mapped[bool] = mapped_column(default=True)
    visitas: Mapped[int] = mapped_column(default=0)
    ultima_visita: Mapped[datetime | None]
    torneo: Mapped[Torneo] = relationship(back_populates="invitaciones")
    jugador: Mapped[Jugador | None] = relationship(lazy="joined")
    inscripcion: Mapped[Inscripcion | None] = relationship(lazy="joined")


class Auditoria(Base):
    __tablename__ = "auditoria"
    id: Mapped[int] = mapped_column(primary_key=True)
    cuando: Mapped[datetime] = mapped_column(default=ahora, index=True)
    admin_id: Mapped[int | None] = mapped_column(ForeignKey("admin.id", ondelete="SET NULL"))
    usuario: Mapped[str | None] = mapped_column(String(64))
    accion: Mapped[str] = mapped_column(String(60))
    entidad: Mapped[str] = mapped_column(String(40))
    entidad_id: Mapped[int | None]
    torneo_id: Mapped[int | None] = mapped_column(index=True)
    resumen: Mapped[str] = mapped_column(String(255))
    antes: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    despues: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    deshecho: Mapped[bool] = mapped_column(default=False)


class Ajuste(Base):
    __tablename__ = "ajuste"
    clave: Mapped[str] = mapped_column(String(60), primary_key=True)
    valor: Mapped[Any] = mapped_column(JSON)
