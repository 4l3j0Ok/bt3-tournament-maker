"""Aplicación FastAPI."""

from __future__ import annotations

import asyncio
import contextlib
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from alembic import command
from alembic.config import Config
from fastapi import APIRouter, Depends, FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.types import Scope

from .config import ajustes
from .db import motor, nueva_sesion
from .media import ErrorImagen
from .rutas import admin, auth, publico
from .rutas.dependencias import host_admin
from .servicios import respaldos
from .servicios.comun import Conflicto, Invalido, NoEncontrado
from .servicios.sembrar import asegurar_admin, sembrar_ejemplo, sembrar_personajes

log = logging.getLogger("bt3")
RAIZ = Path(__file__).resolve().parents[1]


def migrar() -> None:
    cfg = Config(str(RAIZ / "alembic.ini"))
    cfg.set_main_option("script_location", str(RAIZ / "migrations"))
    cfg.attributes["configurar_logs"] = False
    with motor().begin() as conexion:
        cfg.attributes["connection"] = conexion
        command.upgrade(cfg, "head")


def preparar() -> None:
    ajustes().media.mkdir(parents=True, exist_ok=True)
    migrar()
    with nueva_sesion() as db:
        if sembrar_personajes(db):
            db.commit()
        asegurar_admin(db)
        if ajustes().sembrar_ejemplo:
            sembrar_ejemplo(db)


async def respaldo_diario() -> None:
    while True:
        await asyncio.sleep(60)
        try:
            recientes = [r for r in respaldos.listar() if r["nombre"].endswith("-auto.db")]
            from datetime import UTC, datetime, timedelta

            if not recientes or datetime.now(UTC) - recientes[0]["creado"] > timedelta(hours=24):
                await asyncio.to_thread(respaldos.crear, "auto")
                respaldos.rotar()
                log.info("Respaldo automático creado.")
        except Exception:  # pragma: no cover - no debe tumbar la app
            log.exception("Falló el respaldo automático")
        await asyncio.sleep(60 * 60)


@asynccontextmanager
async def ciclo(app: FastAPI) -> AsyncIterator[None]:
    preparar()
    tarea = asyncio.create_task(respaldo_diario())
    yield
    tarea.cancel()
    with contextlib.suppress(asyncio.CancelledError):
        await tarea


class MediaInmutable(StaticFiles):
    async def get_response(self, path: str, scope: Scope):  # type: ignore[override]
        respuesta = await super().get_response(path, scope)
        if respuesta.status_code == 200:
            respuesta.headers["Cache-Control"] = "public, max-age=31536000, immutable"
            respuesta.headers["X-Content-Type-Options"] = "nosniff"
        return respuesta


def crear_app(iniciar: bool = True) -> FastAPI:
    app = FastAPI(
        title="Torneo BT3",
        version="1.0.0",
        lifespan=ciclo if iniciar else None,
        docs_url="/api/docs",
        openapi_url="/api/openapi.json",
        redoc_url=None,
    )

    @app.exception_handler(Conflicto)
    async def _conflicto(_: Request, e: Conflicto) -> JSONResponse:
        return JSONResponse({"detail": e.mensaje, **e.datos}, status_code=409)

    @app.exception_handler(NoEncontrado)
    async def _no_encontrado(_: Request, e: NoEncontrado) -> JSONResponse:
        return JSONResponse({"detail": e.mensaje}, status_code=404)

    @app.exception_handler(Invalido)
    async def _invalido(_: Request, e: Invalido) -> JSONResponse:
        return JSONResponse({"detail": e.mensaje}, status_code=422)

    @app.exception_handler(ErrorImagen)
    async def _imagen(_: Request, e: ErrorImagen) -> JSONResponse:
        return JSONResponse({"detail": str(e)}, status_code=422)

    @app.middleware("http")
    async def _cabeceras(request: Request, siguiente):
        respuesta = await siguiente(request)
        if request.url.path.startswith("/api/"):
            respuesta.headers.setdefault("Cache-Control", "no-store")
            respuesta.headers["X-Content-Type-Options"] = "nosniff"
        if request.url.path.startswith("/api/admin"):
            respuesta.headers["X-Robots-Tag"] = "noindex, nofollow"
        return respuesta

    api = APIRouter(prefix="/api")
    api.include_router(publico.router)
    administracion = APIRouter(prefix="/admin", dependencies=[Depends(host_admin)])
    administracion.include_router(auth.router)
    administracion.include_router(admin.router)
    api.include_router(administracion)

    @api.get("/salud", tags=["sistema"])
    def salud() -> dict[str, str]:
        return {"estado": "ok"}

    app.include_router(api)
    ajustes().media.mkdir(parents=True, exist_ok=True)
    app.mount("/media", MediaInmutable(directory=ajustes().media, check_dir=False), name="media")
    return app


app = crear_app()
