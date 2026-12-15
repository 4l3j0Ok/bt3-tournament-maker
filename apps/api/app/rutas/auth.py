"""Inicio de sesión, cuenta, sesiones y doble factor."""

from __future__ import annotations

import io
import secrets
from datetime import timedelta

import segno
from fastapi import APIRouter, HTTPException, Request, Response
from sqlalchemy import delete, select

from ..config import ajustes
from ..db import ahora
from ..esquemas import CambioClave, CambioUsuario, CodigoTotp, Login, SesionInfo, TotpInicio
from ..esquemas import Yo as YoSalida
from ..modelos import Admin, Sesion
from ..seguridad import (
    hash_token,
    hashear,
    limite_login,
    necesita_rehash,
    token,
    totp_secreto,
    totp_uri,
    totp_valido,
    validar_clave_nueva,
    verificar,
)
from ..servicios.comun import auditar
from .dependencias import DB, Yo, borrar_cookie, ip_de, poner_cookie

router = APIRouter(prefix="/auth", tags=["auth"])


def _yo(admin: Admin, sesion: Sesion) -> YoSalida:
    return YoSalida(
        usuario=admin.usuario,
        csrf=sesion.csrf,
        totp_activo=admin.totp_activo,
        cambio_clave=admin.cambio_clave,
    )


@router.post("/login", response_model=YoSalida)
def login(datos: Login, request: Request, response: Response, db: DB) -> YoSalida:
    ip = ip_de(request)
    claves = (f"ip:{ip}", f"u:{datos.usuario.lower()}")
    espera = limite_login.espera(*claves)
    if espera:
        raise HTTPException(
            status_code=429,
            detail=f"Demasiados intentos. Espera {espera} segundos.",
            headers={"Retry-After": str(espera)},
        )
    admin = db.scalar(select(Admin).where(Admin.usuario == datos.usuario))
    if not verificar(admin.hash if admin else None, datos.clave) or admin is None:
        limite_login.fallo(*claves)
        raise HTTPException(status_code=401, detail="Usuario o contraseña incorrectos.")
    if admin.totp_activo:
        if not datos.codigo:
            raise HTTPException(status_code=401, detail="totp_requerido")
        if not totp_valido(admin.totp_secreto, datos.codigo):
            limite_login.fallo(*claves)
            raise HTTPException(status_code=401, detail="El código de verificación no es válido.")
    limite_login.exito(*claves)
    if necesita_rehash(admin.hash):
        admin.hash = hashear(datos.clave)
    valor = token()
    horas = ajustes().horas_sesion
    sesion = Sesion(
        admin_id=admin.id,
        token_hash=hash_token(valor),
        csrf=secrets.token_urlsafe(24),
        expira=ahora() + timedelta(hours=horas),
        ip=ip,
        agente=(request.headers.get("user-agent") or "")[:255],
    )
    db.add(sesion)
    db.execute(delete(Sesion).where(Sesion.expira < ahora()))
    auditar(db, admin, "login", "admin", admin.id, f"Inicio de sesión desde {ip}")
    db.commit()
    poner_cookie(request, response, valor, horas * 3600)
    return _yo(admin, sesion)


@router.post("/logout", status_code=204)
def logout(yo: Yo, request: Request, response: Response, db: DB) -> None:
    db.delete(yo.sesion)
    db.commit()
    borrar_cookie(request, response)


@router.get("/yo", response_model=YoSalida)
def quien(yo: Yo) -> YoSalida:
    return _yo(yo.admin, yo.sesion)


@router.post("/clave", status_code=204)
def cambiar_clave(datos: CambioClave, yo: Yo, db: DB) -> None:
    if not verificar(yo.admin.hash, datos.actual):
        raise HTTPException(status_code=403, detail="La contraseña actual no es correcta.")
    problema = validar_clave_nueva(datos.nueva)
    if problema:
        raise HTTPException(status_code=422, detail=problema)
    yo.admin.hash = hashear(datos.nueva)
    yo.admin.cambio_clave = ahora()
    db.execute(delete(Sesion).where(Sesion.admin_id == yo.admin.id, Sesion.id != yo.sesion.id))
    auditar(
        db, yo, "cambio_clave", "admin", yo.admin.id, "Cambio de contraseña (se cerraron las otras sesiones)"
    )
    db.commit()


@router.post("/usuario", response_model=YoSalida)
def cambiar_usuario(datos: CambioUsuario, yo: Yo, db: DB) -> YoSalida:
    if not verificar(yo.admin.hash, datos.clave):
        raise HTTPException(status_code=403, detail="La contraseña no es correcta.")
    if db.scalar(select(Admin).where(Admin.usuario == datos.usuario, Admin.id != yo.admin.id)):
        raise HTTPException(status_code=409, detail="Ese usuario ya existe.")
    anterior = yo.admin.usuario
    yo.admin.usuario = datos.usuario
    auditar(
        db, yo, "cambio_usuario", "admin", yo.admin.id, f"Usuario cambiado de {anterior} a {datos.usuario}"
    )
    db.commit()
    return _yo(yo.admin, yo.sesion)


@router.get("/sesiones", response_model=list[SesionInfo])
def sesiones(yo: Yo, db: DB) -> list[SesionInfo]:
    filas = db.scalars(
        select(Sesion)
        .where(Sesion.admin_id == yo.admin.id, Sesion.expira > ahora())
        .order_by(Sesion.ultima.desc())
    )
    return [
        SesionInfo(
            id=s.id,
            creada=s.creada,
            ultima=s.ultima,
            expira=s.expira,
            ip=s.ip,
            agente=s.agente,
            actual=s.id == yo.sesion.id,
        )
        for s in filas
    ]


@router.delete("/sesiones/{sesion_id}", status_code=204)
def cerrar_sesion(sesion_id: int, yo: Yo, db: DB) -> None:
    db.execute(delete(Sesion).where(Sesion.id == sesion_id, Sesion.admin_id == yo.admin.id))
    db.commit()


@router.post("/sesiones/cerrar-otras", status_code=204)
def cerrar_otras(yo: Yo, db: DB) -> None:
    db.execute(delete(Sesion).where(Sesion.admin_id == yo.admin.id, Sesion.id != yo.sesion.id))
    db.commit()


@router.post("/totp/iniciar", response_model=TotpInicio)
def totp_iniciar(yo: Yo, db: DB) -> TotpInicio:
    if yo.admin.totp_activo:
        raise HTTPException(status_code=409, detail="El doble factor ya está activo.")
    secreto = totp_secreto()
    yo.admin.totp_secreto = secreto
    db.commit()
    uri = totp_uri(secreto, yo.admin.usuario)
    salida = io.BytesIO()
    segno.make(uri, error="m").save(salida, kind="svg", scale=5, border=2, dark="#070a17", light="#ffffff")
    return TotpInicio(secreto=secreto, uri=uri, qr_svg=salida.getvalue().decode())


@router.post("/totp/activar", status_code=204)
def totp_activar(datos: CodigoTotp, yo: Yo, db: DB) -> None:
    if not totp_valido(yo.admin.totp_secreto, datos.codigo):
        raise HTTPException(status_code=422, detail="El código no coincide. Revisa la hora del teléfono.")
    yo.admin.totp_activo = True
    auditar(db, yo, "totp_activado", "admin", yo.admin.id, "Doble factor activado")
    db.commit()


@router.post("/totp/desactivar", status_code=204)
def totp_desactivar(datos: CodigoTotp, yo: Yo, db: DB) -> None:
    if not totp_valido(yo.admin.totp_secreto, datos.codigo):
        raise HTTPException(status_code=422, detail="El código no es válido.")
    yo.admin.totp_activo = False
    yo.admin.totp_secreto = None
    auditar(db, yo, "totp_desactivado", "admin", yo.admin.id, "Doble factor desactivado")
    db.commit()
