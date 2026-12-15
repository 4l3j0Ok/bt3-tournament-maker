"""Dependencias compartidas: base de datos, host de administración, sesión y CSRF."""

from __future__ import annotations

from datetime import timedelta
from typing import Annotated
from urllib.parse import urlparse

from fastapi import Depends, HTTPException, Request, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import ajustes
from ..db import ahora, sesion_db
from ..modelos import Admin, Sesion
from ..seguridad import hash_token

COOKIE = "bt3_sesion"
SEGUROS = {"GET", "HEAD", "OPTIONS"}

DB = Annotated[Session, Depends(sesion_db)]


def host_de(request: Request) -> str:
    return (
        (request.headers.get("x-forwarded-host") or request.headers.get("host") or "")
        .split(",")[0]
        .strip()
        .lower()
    )


def ip_de(request: Request) -> str:
    reenviada = request.headers.get("x-forwarded-for")
    if reenviada:
        return reenviada.split(",")[0].strip()[:64]
    return request.client.host if request.client else "?"


def es_https(request: Request) -> bool:
    proto = request.headers.get("x-forwarded-proto") or request.url.scheme
    return proto.split(",")[0].strip() == "https"


def host_admin(request: Request) -> None:
    """El panel solo responde en los hosts configurados (p. ej. el de NetBird). En el resto, 404."""
    permitidos = ajustes().hosts_admin
    if permitidos and host_de(request) not in permitidos:
        raise HTTPException(status_code=404, detail="Not Found")


def poner_cookie(request: Request, response: Response, valor: str, max_age: int) -> None:
    segura = ajustes().cookie_segura
    response.set_cookie(
        COOKIE,
        valor,
        max_age=max_age,
        httponly=True,
        samesite="strict",
        secure=es_https(request) if segura is None else segura,
        path="/",
    )


def borrar_cookie(request: Request, response: Response) -> None:
    response.delete_cookie(COOKIE, path="/", samesite="strict", httponly=True)


class Autenticado:
    def __init__(self, admin: Admin, sesion: Sesion):
        self.admin = admin
        self.sesion = sesion
        self.id = admin.id
        self.usuario = admin.usuario


def autenticado(request: Request, db: DB) -> Autenticado:
    valor = request.cookies.get(COOKIE)
    if not valor:
        raise HTTPException(status_code=401, detail="Inicia sesión para continuar.")
    sesion = db.scalar(select(Sesion).where(Sesion.token_hash == hash_token(valor)))
    momento = ahora()
    if sesion is None or sesion.expira <= momento:
        raise HTTPException(status_code=401, detail="La sesión expiró. Vuelve a iniciar sesión.")
    admin = db.get(Admin, sesion.admin_id)
    if admin is None:
        raise HTTPException(status_code=401, detail="La sesión no es válida.")
    if request.method not in SEGUROS:
        origen = request.headers.get("origin")
        if origen and urlparse(origen).netloc.lower() != host_de(request):
            raise HTTPException(status_code=403, detail="Origen no permitido.")
        if request.headers.get("x-csrf-token") != sesion.csrf:
            raise HTTPException(status_code=403, detail="Falta el token de seguridad. Recarga la página.")
    if momento - sesion.ultima > timedelta(minutes=5):
        sesion.ultima = momento
        tope = sesion.creada + timedelta(days=30)
        sesion.expira = min(tope, max(sesion.expira, momento + timedelta(hours=ajustes().horas_sesion)))
        db.commit()
    return Autenticado(admin, sesion)


Yo = Annotated[Autenticado, Depends(autenticado)]
