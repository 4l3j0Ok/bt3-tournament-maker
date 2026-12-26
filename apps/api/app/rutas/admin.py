"""API del panel de administración. Toda ruta exige sesión, y las de escritura, token CSRF."""

from __future__ import annotations

import json
from typing import Annotated, Any

from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from pydantic import ValidationError
from sqlalchemy import func, select, update

from .. import media
from ..config import ajustes
from ..esquemas import (
    AuditoriaFila,
    CambioEstado,
    Duplicar,
    EtapaAdmin,
    EtapaCambio,
    EtapaNueva,
    Fusionar,
    Generado,
    Generar,
    GrupoAdmin,
    Grupos,
    InscripcionAdmin,
    InscripcionCambio,
    InscripcionNueva,
    InvitacionAdmin,
    InvitacionCambio,
    InvitacionLote,
    InvitacionNueva,
    JugadorAdmin,
    JugadorCambio,
    JugadorNuevo,
    ListaInvitaciones,
    Lote,
    LoteInvitaciones,
    LoteResultado,
    Mensaje,
    Orden,
    Panel,
    PartidoCambio,
    PersonajeAdmin,
    PersonajeCambio,
    PersonajeNuevo,
    Plantilla,
    Programar,
    Respaldo,
    Resultado,
    ResultadoCarga,
    Secciones,
    Sitio,
    SitioCambio,
    Textos,
    TorneoAdmin,
    TorneoCambio,
    TorneoFila,
    TorneoNuevo,
)
from ..modelos import Ajuste, Auditoria, Etapa, Inscripcion, Invitacion, Jugador, Personaje, Solicitud, Torneo
from ..motor import PLANTILLAS, validar_config
from ..servicios import estado as svc
from ..servicios import estructura, jugadores, mensajes, partidos, respaldos, torneos
from ..servicios import invitaciones as invs
from ..servicios.comun import (
    Conflicto,
    Invalido,
    NoEncontrado,
    auditar,
    cargar_torneo,
    slug_unico,
    tocar,
    tocar_por_jugador,
    tocar_todos,
    tono_de,
)
from ..servicios.comun import sitio as sitio_actual
from .dependencias import DB, Yo, host_de

router = APIRouter(tags=["admin"])


def _solicitud_dict(s: Solicitud) -> dict:
    return {
        "id": s.id,
        "apodo": s.apodo,
        "contacto": s.contacto,
        "origen": s.origen,
        "bio": s.bio,
        "personaje": s.personaje.nombre if s.personaje else None,
        "foto": media.imagen(s.foto),
        "estado": s.estado,
        "creada": s.creada,
    }


@router.get("/torneos/{torneo_id}/solicitudes")
def solicitudes(torneo_id: int, db: DB):
    cargar_torneo(db, torneo_id)
    return [
        _solicitud_dict(s)
        for s in db.scalars(
            select(Solicitud).where(Solicitud.torneo_id == torneo_id).order_by(Solicitud.id.desc())
        ).unique()
    ]


@router.post("/solicitudes/{solicitud_id}/{decision}")
def decidir_solicitud(solicitud_id: int, decision: str, db: DB, yo: Yo):
    if decision not in ("confirmar", "rechazar"):
        raise HTTPException(status_code=404, detail="Acción no encontrada.")
    s = db.get(Solicitud, solicitud_id)
    if not s:
        raise NoEncontrado("Solicitud")
    estado = "confirmada" if decision == "confirmar" else "rechazada"
    resultado = db.execute(
        update(Solicitud)
        .where(Solicitud.id == solicitud_id, Solicitud.estado == "pendiente")
        .values(estado=estado)
    )
    if resultado.rowcount != 1:
        raise Conflicto("Esta solicitud ya fue revisada.")
    if decision == "confirmar":
        t = cargar_torneo(db, s.torneo_id)
        cierre = invs.cierre_de(t)
        if cierre:
            raise Conflicto(cierre)
        if db.scalar(select(Jugador).where(func.lower(Jugador.apodo) == s.apodo.lower())):
            raise Conflicto("Ese apodo ya existe en el catálogo. Revisa la solicitud antes de inscribir.")
        if s.personaje_id is not None:
            p = db.get(Personaje, s.personaje_id)
            if not p or not p.activo:
                raise Conflicto("El personaje elegido ya no está disponible.")
        j = jugadores.crear_jugador(db, JugadorNuevo(apodo=s.apodo, bio=s.bio, personaje_id=s.personaje_id))
        j.foto_id = s.foto_id
        jugadores.inscribir(db, t.id, InscripcionNueva(jugador_id=j.id, personaje_id=s.personaje_id))
    auditar(db, yo, f"solicitud_{estado}", "solicitud", s.id, s.apodo, s.torneo_id)
    db.commit()
    db.refresh(s)
    return _solicitud_dict(s)


# ── conversión ──────────────────────────────────────────────────────────────
def jugador_admin(db: DB, j: Jugador, torneos_n: int | None = None) -> JugadorAdmin:
    if torneos_n is None:
        torneos_n = (
            db.scalar(select(func.count()).select_from(Inscripcion).where(Inscripcion.jugador_id == j.id))
            or 0
        )
    img = media.imagen(j.foto)
    return JugadorAdmin(
        id=j.id,
        slug=j.slug,
        apodo=j.apodo,
        nombre_real=j.nombre_real,
        bio=j.bio,
        contacto=j.contacto,
        foto=img,  # type: ignore[arg-type]
        mostrar_foto=j.mostrar_foto,
        tono=j.tono,
        tono_efectivo=tono_de(j.id, j.tono),
        personaje=svc.personaje_publico(j.personaje),
        archivado=j.archivado,
        torneos=torneos_n,
        creado=j.creado,
    )


def torneo_admin(db: DB, torneo_id: int) -> TorneoAdmin:
    t = cargar_torneo(db, torneo_id)
    img = media.imagen(t.portada)
    return TorneoAdmin(
        id=t.id,
        slug=t.slug,
        titulo=t.titulo,
        kicker=t.kicker,
        subtitulo=t.subtitulo,
        estado=t.estado,  # type: ignore[arg-type]
        es_actual=t.es_actual,
        fecha_inicio=t.fecha_inicio,
        zona_horaria=t.zona_horaria,
        lugar=t.lugar,
        latitud=t.latitud,
        longitud=t.longitud,
        cupos=t.cupos,
        inscripcion_url=t.inscripcion_url,
        portada=img,  # type: ignore[arg-type]
        textos=Textos.model_validate(t.textos or {}),
        secciones=Secciones.model_validate(t.secciones or {}),
        reglas=list(t.reglas or []),
        vista_previa=t.vista_previa,
        creado=t.creado,
        actualizado=t.actualizado,
        etapas=[
            EtapaAdmin(
                id=e.id,
                orden=e.orden,
                tipo=e.tipo,
                nombre=e.nombre,
                descripcion=e.descripcion,
                config=e.config or {},
                generada=e.generada,
                semilla_sorteo=e.semilla_sorteo,
                grupos=[
                    GrupoAdmin(id=g.id, nombre=g.nombre, orden=g.orden, miembros=g.miembros) for g in e.grupos
                ],
                resultados=estructura.con_resultados(e),
            )
            for e in t.etapas
        ],
        inscripciones=[
            InscripcionAdmin(
                id=i.id,
                jugador=jugador_admin(db, i.jugador, 0),
                personaje=svc.personaje_publico(i.personaje),
                semilla=i.semilla,
                retirado=i.retirado,
                nota=i.nota,
            )
            for i in svc.orden_inscripciones(t.inscripciones)
        ],
        calculo=svc.estado_publico(db, t.id, vista_previa=t.estado == "borrador"),
    )


def auditoria_fila(a: Auditoria) -> AuditoriaFila:
    return AuditoriaFila(
        id=a.id,
        cuando=a.cuando,
        usuario=a.usuario,
        accion=a.accion,
        entidad=a.entidad,
        entidad_id=a.entidad_id,
        torneo_id=a.torneo_id,
        resumen=a.resumen,
        deshecho=a.deshecho,
        deshacible=a.accion in ("resultado", "resultado_borrado") and not a.deshecho,
    )


def _torneo(db: DB, torneo_id: int) -> Torneo:
    t = db.get(Torneo, torneo_id)
    if t is None:
        raise NoEncontrado("Torneo")
    return t


def _etapa(db: DB, etapa_id: int) -> Etapa:
    e = db.get(Etapa, etapa_id)
    if e is None:
        raise NoEncontrado("Etapa")
    return e


async def _leer(archivo: UploadFile) -> bytes:
    limite = ajustes().max_subida_mb * 1024 * 1024
    datos = await archivo.read(limite + 1)
    if len(datos) > limite:
        raise Invalido(f"La imagen pesa más de {ajustes().max_subida_mb} MB.")
    return datos


def _recorte(
    x: float | None, y: float | None, ancho: float | None, alto: float | None
) -> media.Recorte | None:
    if None in (x, y, ancho, alto):
        return None
    return media.Recorte(x, y, ancho, alto)  # type: ignore[arg-type]


Recorte = Annotated[float | None, Form()]


# ── panel ───────────────────────────────────────────────────────────────────
@router.get("/panel", response_model=Panel)
def panel(yo: Yo, db: DB) -> Panel:
    actual = svc.torneo_actual(db)
    return Panel(
        actual=svc.resumen(db, actual) if actual else None,
        calculo=svc.estado_publico(db, actual.id) if actual else None,
        torneos=db.scalar(select(func.count()).select_from(Torneo)) or 0,
        jugadores=db.scalar(select(func.count()).select_from(Jugador).where(Jugador.archivado.is_(False)))
        or 0,
        borradores=db.scalar(select(func.count()).select_from(Torneo).where(Torneo.estado == "borrador"))
        or 0,
        ultimos=[auditoria_fila(a) for a in partidos.ultimos_cambios(db, None, 12)],
    )


@router.get("/plantillas", response_model=list[Plantilla])
def plantillas(yo: Yo) -> list[Plantilla]:
    return [Plantilla(id=k, **v) for k, v in PLANTILLAS.items()]


@router.post("/config/validar")
def validar(yo: Yo, datos: EtapaNueva) -> dict[str, Any]:
    try:
        return validar_config(datos.tipo, datos.config)
    except ValidationError as e:
        raise HTTPException(status_code=422, detail=e.errors(include_url=False, include_context=False)) from e


# ── torneos ─────────────────────────────────────────────────────────────────
@router.get("/torneos", response_model=list[TorneoFila])
def listar_torneos(yo: Yo, db: DB) -> list[TorneoFila]:
    salida = []
    for t in db.scalars(select(Torneo).order_by(Torneo.es_actual.desc(), Torneo.actualizado.desc())):
        completo = cargar_torneo(db, t.id)
        calc = svc.calcular_torneo(completo)
        base = svc.resumen(db, completo, calc).model_dump()
        salida.append(
            TorneoFila(
                **base,
                actualizado=t.actualizado,
                jugados=calc.jugados,
                total=calc.total,
                etapas=len(completo.etapas),
            )
        )
    return salida


@router.post("/torneos", response_model=TorneoAdmin, status_code=201)
def crear_torneo(datos: TorneoNuevo, yo: Yo, db: DB) -> TorneoAdmin:
    t = torneos.crear(db, datos)
    auditar(db, yo, "crear", "torneo", t.id, f"Torneo creado: {t.titulo}", t.id)
    db.commit()
    return torneo_admin(db, t.id)


@router.post("/torneos/importar", response_model=TorneoAdmin, status_code=201)
async def importar_torneo(yo: Yo, db: DB, archivo: UploadFile = File(...)) -> TorneoAdmin:
    try:
        datos = json.loads((await archivo.read(5 * 1024 * 1024)).decode("utf8"))
    except (ValueError, UnicodeDecodeError) as e:
        raise Invalido("El archivo no es un JSON válido.") from e
    try:
        t = torneos.importar(db, datos)
    except (KeyError, TypeError) as e:
        raise Invalido(f"Al archivo le falta información: {e}") from e
    auditar(db, yo, "importar", "torneo", t.id, f"Torneo importado: {t.titulo}", t.id)
    db.commit()
    return torneo_admin(db, t.id)


@router.get("/torneos/{torneo_id}", response_model=TorneoAdmin)
def ver_torneo(torneo_id: int, yo: Yo, db: DB) -> TorneoAdmin:
    return torneo_admin(db, torneo_id)


@router.patch("/torneos/{torneo_id}", response_model=TorneoAdmin)
def editar_torneo(torneo_id: int, datos: TorneoCambio, yo: Yo, db: DB) -> TorneoAdmin:
    t = _torneo(db, torneo_id)
    cambios = datos.model_dump(exclude_unset=True)
    if cambios.get("slug") and slug_unico(db, Torneo, cambios["slug"], excluir_id=t.id) != cambios["slug"]:
        raise Conflicto("Ya hay otro torneo con esa dirección.")
    if "textos" in cambios and cambios["textos"] is not None:
        cambios["textos"] = Textos.model_validate({**(t.textos or {}), **cambios["textos"]}).model_dump()
    if "secciones" in cambios and cambios["secciones"] is not None:
        cambios["secciones"] = Secciones.model_validate(
            {**(t.secciones or {}), **cambios["secciones"]}
        ).model_dump()
    if "reglas" in cambios and cambios["reglas"] is not None:
        cambios["reglas"] = [r.strip() for r in cambios["reglas"] if r and r.strip()]
    if "inscripcion_url" in cambios:
        cambios["inscripcion_url"] = str(cambios["inscripcion_url"]) if cambios["inscripcion_url"] else None
    lat, lon = cambios.get("latitud", t.latitud), cambios.get("longitud", t.longitud)
    if (lat is None) != (lon is None):
        raise Invalido("La ubicación necesita latitud y longitud.")
    for campo, valor in cambios.items():
        if campo in ("titulo", "zona_horaria", "cupos") and valor is None:
            continue
        setattr(t, campo, valor)
    tocar(db, t.id)
    auditar(db, yo, "editar", "torneo", t.id, f"Datos editados: {', '.join(cambios) or 'sin cambios'}", t.id)
    db.commit()
    return torneo_admin(db, t.id)


@router.delete("/torneos/{torneo_id}", status_code=204)
def borrar_torneo(torneo_id: int, yo: Yo, db: DB) -> None:
    t = _torneo(db, torneo_id)
    respaldos.crear("borrado")
    auditar(db, yo, "borrar", "torneo", t.id, f"Torneo borrado: {t.titulo}")
    invs.borrar_archivos_de(t)
    db.delete(t)
    db.commit()


@router.post("/torneos/{torneo_id}/duplicar", response_model=TorneoAdmin, status_code=201)
def duplicar_torneo(torneo_id: int, datos: Duplicar, yo: Yo, db: DB) -> TorneoAdmin:
    t = torneos.duplicar(db, torneo_id, datos.titulo, datos.con_inscritos)
    auditar(db, yo, "duplicar", "torneo", t.id, f"Duplicado como {t.titulo}", t.id)
    db.commit()
    return torneo_admin(db, t.id)


@router.post("/torneos/{torneo_id}/actual", response_model=TorneoAdmin)
def marcar_actual(torneo_id: int, yo: Yo, db: DB) -> TorneoAdmin:
    torneos.marcar_actual(db, torneo_id)
    auditar(db, yo, "actual", "torneo", torneo_id, "Marcado como torneo actual", torneo_id)
    db.commit()
    return torneo_admin(db, torneo_id)


@router.delete("/torneos/{torneo_id}/actual", response_model=TorneoAdmin)
def quitar_actual(torneo_id: int, yo: Yo, db: DB) -> TorneoAdmin:
    torneos.quitar_actual(db, torneo_id)
    db.commit()
    return torneo_admin(db, torneo_id)


@router.post("/torneos/{torneo_id}/estado", response_model=TorneoAdmin)
def cambiar_estado(torneo_id: int, datos: CambioEstado, yo: Yo, db: DB) -> TorneoAdmin:
    t = torneos.cambiar_estado(db, torneo_id, datos.estado)
    auditar(db, yo, "estado", "torneo", t.id, f"Estado: {datos.estado}", t.id)
    db.commit()
    return torneo_admin(db, torneo_id)


@router.post("/torneos/{torneo_id}/vista-previa", response_model=Mensaje)
def vista_previa(torneo_id: int, yo: Yo, db: DB) -> Mensaje:
    token = torneos.token_vista_previa(db, torneo_id)
    db.commit()
    return Mensaje(texto=token)


@router.post("/torneos/{torneo_id}/portada", response_model=TorneoAdmin)
async def subir_portada(
    torneo_id: int,
    yo: Yo,
    db: DB,
    archivo: UploadFile = File(...),
    x: Recorte = None,
    y: Recorte = None,
    ancho: Recorte = None,
    alto: Recorte = None,
) -> TorneoAdmin:
    t = _torneo(db, torneo_id)
    m = media.procesar(db, await _leer(archivo), "portada", _recorte(x, y, ancho, alto), archivo.filename)
    t.portada = m
    tocar(db, t.id)
    auditar(db, yo, "portada", "torneo", t.id, "Portada actualizada", t.id)
    db.commit()
    return torneo_admin(db, t.id)


@router.delete("/torneos/{torneo_id}/portada", response_model=TorneoAdmin)
def quitar_portada(torneo_id: int, yo: Yo, db: DB) -> TorneoAdmin:
    t = _torneo(db, torneo_id)
    t.portada = None
    tocar(db, t.id)
    db.commit()
    return torneo_admin(db, t.id)


@router.get("/torneos/{torneo_id}/exportar")
def exportar_torneo(torneo_id: int, yo: Yo, db: DB) -> JSONResponse:
    datos = torneos.exportar(db, torneo_id)
    return JSONResponse(
        datos,
        headers={"Content-Disposition": f'attachment; filename="torneo-{datos["torneo"]["slug"]}.json"'},
    )


@router.get("/torneos/{torneo_id}/mensaje", response_model=Mensaje)
def mensaje(torneo_id: int, request: Request, yo: Yo, db: DB, tipo: str = "proximos") -> Mensaje:
    t = _torneo(db, torneo_id)
    e = svc.estado_publico(db, t.id)
    base = ajustes().url_publica
    url = (f"{base}/" if t.es_actual else f"{base}/torneos/{t.slug}") if base else None
    return Mensaje(texto=mensajes.whatsapp(e, tipo, url))


@router.get("/torneos/{torneo_id}/auditoria", response_model=list[AuditoriaFila])
def auditoria_torneo(torneo_id: int, yo: Yo, db: DB, limite: int = 100) -> list[AuditoriaFila]:
    return [auditoria_fila(a) for a in partidos.ultimos_cambios(db, torneo_id, min(limite, 500))]


@router.post("/torneos/{torneo_id}/programar", response_model=TorneoAdmin)
def programar(torneo_id: int, datos: Programar, yo: Yo, db: DB) -> TorneoAdmin:
    partidos.programar(db, yo, torneo_id, datos.partidos, datos.inicio, datos.intervalo_min)
    db.commit()
    return torneo_admin(db, torneo_id)


# ── invitaciones ────────────────────────────────────────────────────────────
def _invitacion(db: DB, invitacion_id: int) -> Invitacion:
    inv = db.get(Invitacion, invitacion_id)
    if inv is None:
        raise NoEncontrado("Invitación")
    return inv


@router.get("/torneos/{torneo_id}/invitaciones", response_model=ListaInvitaciones)
def listar_invitaciones(torneo_id: int, yo: Yo, db: DB) -> ListaInvitaciones:
    _torneo(db, torneo_id)
    return ListaInvitaciones(
        invitaciones=[invs.admin_modelo(i) for i in invs.listar(db, torneo_id)],
        organizador_sugerido=invs.organizador_sugerido(db),
        base_publica=ajustes().url_publica or None,
    )


@router.post("/torneos/{torneo_id}/invitaciones", response_model=InvitacionAdmin, status_code=201)
def crear_invitacion(torneo_id: int, datos: InvitacionNueva, yo: Yo, db: DB) -> InvitacionAdmin:
    inv = invs.crear(
        db, yo, torneo_id, datos.destinatario, datos.jugador_id, datos.organizador, datos.dias_validez
    )
    auditar(
        db, yo, "invitacion", "invitacion", inv.id, f"Invitación creada para {inv.destinatario}", torneo_id
    )
    db.commit()
    return invs.admin_modelo(inv)


@router.post("/torneos/{torneo_id}/invitaciones/lote", response_model=LoteInvitaciones, status_code=201)
def crear_invitaciones_lote(torneo_id: int, datos: InvitacionLote, yo: Yo, db: DB) -> LoteInvitaciones:
    creadas, omitidas = invs.crear_lote(
        db, yo, torneo_id, datos.destinatarios, datos.organizador, datos.dias_validez
    )
    auditar(
        db, yo, "invitacion", "torneo", torneo_id, f"{len(creadas)} invitaciones creadas en lote", torneo_id
    )
    db.commit()
    return LoteInvitaciones(creadas=[invs.admin_modelo(i) for i in creadas], omitidas=omitidas)


@router.patch("/invitaciones/{invitacion_id}", response_model=InvitacionAdmin)
def editar_invitacion(invitacion_id: int, datos: InvitacionCambio, yo: Yo, db: DB) -> InvitacionAdmin:
    inv = _invitacion(db, invitacion_id)
    cambios = datos.model_dump(exclude_unset=True)
    invs.cambiar(db, inv, cambios)
    resumen = f"Invitación de {inv.destinatario} editada ({', '.join(cambios) or 'sin cambios'})"
    auditar(db, yo, "invitacion", "invitacion", inv.id, resumen, inv.torneo_id)
    db.commit()
    return invs.admin_modelo(inv)


@router.post("/invitaciones/{invitacion_id}/regenerar", response_model=InvitacionAdmin)
def regenerar_invitacion(invitacion_id: int, yo: Yo, db: DB) -> InvitacionAdmin:
    inv = _invitacion(db, invitacion_id)
    invs.regenerar(db, inv)
    auditar(
        db,
        yo,
        "invitacion",
        "invitacion",
        inv.id,
        f"Imagen de la invitación de {inv.destinatario} regenerada",
        inv.torneo_id,
    )
    db.commit()
    return invs.admin_modelo(inv)


@router.post("/invitaciones/{invitacion_id}/reabrir", response_model=InvitacionAdmin)
def reabrir_invitacion(invitacion_id: int, yo: Yo, db: DB) -> InvitacionAdmin:
    inv = _invitacion(db, invitacion_id)
    invs.reabrir(db, inv)
    auditar(
        db,
        yo,
        "invitacion",
        "invitacion",
        inv.id,
        f"Invitación de {inv.destinatario} reabierta",
        inv.torneo_id,
    )
    db.commit()
    return invs.admin_modelo(inv)


@router.delete("/invitaciones/{invitacion_id}", status_code=204)
def borrar_invitacion(invitacion_id: int, yo: Yo, db: DB) -> None:
    inv = _invitacion(db, invitacion_id)
    auditar(
        db, yo, "invitacion", "invitacion", inv.id, f"Invitación de {inv.destinatario} borrada", inv.torneo_id
    )
    invs.borrar(db, inv)
    db.commit()


# ── etapas ──────────────────────────────────────────────────────────────────
@router.post("/torneos/{torneo_id}/etapas", response_model=TorneoAdmin, status_code=201)
def crear_etapa(torneo_id: int, datos: EtapaNueva, yo: Yo, db: DB) -> TorneoAdmin:
    t = cargar_torneo(db, torneo_id)
    try:
        cfg = validar_config(datos.tipo, datos.config)
    except ValidationError as e:
        raise HTTPException(status_code=422, detail=e.errors(include_url=False, include_context=False)) from e
    orden = max((e.orden for e in t.etapas), default=0) + 1
    db.add(
        Etapa(
            torneo_id=t.id,
            orden=orden,
            tipo=datos.tipo,
            nombre=datos.nombre or estructura.nombre_por_defecto(datos.tipo),
            descripcion=datos.descripcion,
            config=cfg,
        )
    )
    tocar(db, t.id)
    auditar(db, yo, "crear", "etapa", None, f"Etapa agregada: {datos.nombre or datos.tipo}", t.id)
    db.commit()
    return torneo_admin(db, t.id)


@router.patch("/etapas/{etapa_id}", response_model=TorneoAdmin)
def editar_etapa(etapa_id: int, datos: EtapaCambio, yo: Yo, db: DB) -> TorneoAdmin:
    e = _etapa(db, etapa_id)
    cambios = datos.model_dump(exclude_unset=True)
    regenerar = False
    if cambios.get("config") is not None:
        try:
            _, regenerar = estructura.cambiar_config(e, cambios["config"])
        except ValidationError as err:
            raise HTTPException(
                status_code=422, detail=err.errors(include_url=False, include_context=False)
            ) from err
    if cambios.get("nombre"):
        e.nombre = cambios["nombre"]
    if "descripcion" in cambios:
        e.descripcion = cambios["descripcion"] or None
    tocar(db, e.torneo_id)
    auditar(db, yo, "editar", "etapa", e.id, f"Etapa editada: {e.nombre}", e.torneo_id)
    db.commit()
    salida = torneo_admin(db, e.torneo_id)
    if regenerar:
        return JSONResponse(  # type: ignore[return-value]
            salida.model_dump(mode="json")
            | {"aviso": "Cambiaste la estructura: regenera la etapa para aplicarlo."}
        )
    return salida


@router.delete("/etapas/{etapa_id}", response_model=TorneoAdmin)
def borrar_etapa(etapa_id: int, yo: Yo, db: DB, forzar: bool = False) -> TorneoAdmin:
    e = _etapa(db, etapa_id)
    cargados = estructura.con_resultados(e)
    if cargados and not forzar:
        raise Conflicto(
            f"La etapa tiene {cargados} resultado(s).", {"resultados": cargados, "requiere_forzar": True}
        )
    torneo_id = e.torneo_id
    db.delete(e)
    db.flush()
    for n, x in enumerate(
        db.scalars(select(Etapa).where(Etapa.torneo_id == torneo_id).order_by(Etapa.orden)), start=1
    ):
        x.orden = n
    tocar(db, torneo_id)
    auditar(db, yo, "borrar", "etapa", etapa_id, f"Etapa borrada: {e.nombre}", torneo_id)
    db.commit()
    return torneo_admin(db, torneo_id)


@router.post("/torneos/{torneo_id}/etapas/orden", response_model=TorneoAdmin)
def ordenar_etapas(torneo_id: int, datos: Orden, yo: Yo, db: DB) -> TorneoAdmin:
    t = cargar_torneo(db, torneo_id)
    if sorted(datos.ids) != sorted(e.id for e in t.etapas):
        raise Invalido("La lista debe tener todas las etapas del torneo.")
    if any(e.generada for e in t.etapas):
        raise Conflicto("No se pueden reordenar etapas ya generadas. Borra su estructura primero.")
    por_id = {e.id: e for e in t.etapas}
    for n, i in enumerate(datos.ids, start=1):
        por_id[i].orden = -n
    db.flush()
    for e in por_id.values():
        e.orden = -e.orden
    tocar(db, t.id)
    db.commit()
    return torneo_admin(db, t.id)


@router.post("/etapas/{etapa_id}/generar", response_model=Generado)
def generar_etapa(etapa_id: int, datos: Generar, yo: Yo, db: DB) -> Generado:
    e = _etapa(db, etapa_id)
    if estructura.con_resultados(e) and datos.forzar:
        respaldos.crear("regenerar")
    salida = estructura.generar(db, e.torneo_id, e.id, datos.semilla, datos.forzar)
    auditar(
        db,
        yo,
        "generar",
        "etapa",
        e.id,
        f"Etapa generada: {e.nombre} ({salida['partidos']} partidos)",
        e.torneo_id,
    )
    db.commit()
    return Generado(**salida)


@router.post("/etapas/{etapa_id}/vaciar", response_model=TorneoAdmin)
def vaciar_etapa(etapa_id: int, yo: Yo, db: DB, forzar: bool = False) -> TorneoAdmin:
    e = _etapa(db, etapa_id)
    estructura.borrar_estructura(db, e, forzar)
    auditar(db, yo, "vaciar", "etapa", e.id, f"Estructura borrada: {e.nombre}", e.torneo_id)
    db.commit()
    return torneo_admin(db, e.torneo_id)


@router.post("/etapas/{etapa_id}/ronda", response_model=TorneoAdmin)
def ronda_suizo(etapa_id: int, yo: Yo, db: DB) -> TorneoAdmin:
    e = _etapa(db, etapa_id)
    n = estructura.siguiente_ronda_suizo(db, e.torneo_id, e.id)
    auditar(db, yo, "ronda", "etapa", e.id, f"Nueva ronda suiza ({n} partidos)", e.torneo_id)
    db.commit()
    return torneo_admin(db, e.torneo_id)


@router.put("/etapas/{etapa_id}/grupos", response_model=TorneoAdmin)
def editar_grupos(etapa_id: int, datos: Grupos, yo: Yo, db: DB) -> TorneoAdmin:
    e = _etapa(db, etapa_id)
    estructura.grupos_manuales(db, e.torneo_id, e.id, [g.model_dump() for g in datos.grupos], datos.forzar)
    auditar(db, yo, "grupos", "etapa", e.id, f"Grupos ajustados a mano: {e.nombre}", e.torneo_id)
    db.commit()
    return torneo_admin(db, e.torneo_id)


@router.put("/etapas/{etapa_id}/semillas", response_model=TorneoAdmin)
def semillas_etapa(etapa_id: int, datos: Orden, yo: Yo, db: DB) -> TorneoAdmin:
    e = _etapa(db, etapa_id)
    validos = set(db.scalars(select(Inscripcion.id).where(Inscripcion.torneo_id == e.torneo_id)))
    if any(i not in validos for i in datos.ids):
        raise Invalido("Hay jugadores que no están inscritos en el torneo.")
    e.config = {**(e.config or {}), "semillas_manuales": datos.ids}
    tocar(db, e.torneo_id)
    auditar(
        db, yo, "semillas", "etapa", e.id, f"Semillas manuales en {e.nombre}: {len(datos.ids)}", e.torneo_id
    )
    db.commit()
    return torneo_admin(db, e.torneo_id)


# ── inscripciones ───────────────────────────────────────────────────────────
@router.post("/torneos/{torneo_id}/inscripciones", response_model=TorneoAdmin, status_code=201)
def inscribir(torneo_id: int, datos: InscripcionNueva, yo: Yo, db: DB) -> TorneoAdmin:
    i = jugadores.inscribir(db, torneo_id, datos)
    auditar(db, yo, "inscribir", "inscripcion", i.id, f"Inscrito: {i.jugador.apodo}", torneo_id)
    db.commit()
    return torneo_admin(db, torneo_id)


@router.post("/torneos/{torneo_id}/inscripciones/lote", response_model=LoteResultado)
def inscribir_lote(torneo_id: int, datos: Lote, yo: Yo, db: DB) -> LoteResultado:
    salida = jugadores.inscribir_lote(db, torneo_id, datos.texto)
    auditar(
        db,
        yo,
        "inscribir",
        "torneo",
        torneo_id,
        f"Inscripción en lote: {len(salida['inscritos'])}",
        torneo_id,
    )
    db.commit()
    return LoteResultado(**salida)


@router.patch("/inscripciones/{inscripcion_id}", response_model=TorneoAdmin)
def editar_inscripcion(inscripcion_id: int, datos: InscripcionCambio, yo: Yo, db: DB) -> TorneoAdmin:
    i = db.get(Inscripcion, inscripcion_id)
    if i is None:
        raise NoEncontrado("Inscripción")
    cambios = datos.model_dump(exclude_unset=True)
    if cambios.get("personaje_id") is not None and db.get(Personaje, cambios["personaje_id"]) is None:
        raise Invalido("El personaje no existe.")
    for campo, valor in cambios.items():
        if campo == "retirado" and valor is None:
            continue
        setattr(i, campo, valor)
    if "retirado" in cambios:
        accion = "retirado" if i.retirado else "reincorporado"
        auditar(db, yo, accion, "inscripcion", i.id, f"{i.jugador.apodo} {accion}", i.torneo_id)
    tocar(db, i.torneo_id)
    db.commit()
    return torneo_admin(db, i.torneo_id)


@router.delete("/inscripciones/{inscripcion_id}", response_model=TorneoAdmin)
def desinscribir(inscripcion_id: int, yo: Yo, db: DB) -> TorneoAdmin:
    torneo_id = jugadores.desinscribir(db, inscripcion_id)
    auditar(db, yo, "desinscribir", "inscripcion", inscripcion_id, "Inscripción borrada", torneo_id)
    db.commit()
    return torneo_admin(db, torneo_id)


@router.put("/torneos/{torneo_id}/semillas", response_model=TorneoAdmin)
def ordenar_semillas(torneo_id: int, datos: Orden, yo: Yo, db: DB) -> TorneoAdmin:
    jugadores.ordenar_semillas(db, torneo_id, datos.ids)
    db.commit()
    return torneo_admin(db, torneo_id)


@router.post("/torneos/{torneo_id}/semillas/mezclar", response_model=TorneoAdmin)
def mezclar_semillas(torneo_id: int, yo: Yo, db: DB) -> TorneoAdmin:
    jugadores.mezclar_semillas(db, torneo_id)
    auditar(db, yo, "semillas", "torneo", torneo_id, "Semillas sorteadas al azar", torneo_id)
    db.commit()
    return torneo_admin(db, torneo_id)


# ── partidos ────────────────────────────────────────────────────────────────
@router.put("/partidos/{partido_id}/resultado", response_model=ResultadoCarga)
def cargar_resultado(partido_id: int, datos: Resultado, yo: Yo, db: DB) -> ResultadoCarga:
    salida = partidos.cargar_resultado(db, yo, partido_id, datos)
    db.commit()
    return ResultadoCarga(**salida)


@router.delete("/partidos/{partido_id}/resultado", status_code=204)
def borrar_resultado(partido_id: int, yo: Yo, db: DB) -> None:
    partidos.borrar_resultado(db, yo, partido_id)
    db.commit()


@router.patch("/partidos/{partido_id}", status_code=204)
def editar_partido(partido_id: int, datos: PartidoCambio, yo: Yo, db: DB) -> None:
    partidos.cambiar(db, yo, partido_id, datos)
    db.commit()


@router.post("/auditoria/{auditoria_id}/deshacer", response_model=Mensaje)
def deshacer(auditoria_id: int, yo: Yo, db: DB) -> Mensaje:
    resumen = partidos.deshacer(db, yo, auditoria_id)
    db.commit()
    return Mensaje(texto=resumen)


@router.get("/auditoria", response_model=list[AuditoriaFila])
def auditoria(yo: Yo, db: DB, limite: int = 200) -> list[AuditoriaFila]:
    return [auditoria_fila(a) for a in partidos.ultimos_cambios(db, None, min(limite, 1000))]


# ── jugadores ───────────────────────────────────────────────────────────────
@router.get("/jugadores", response_model=list[JugadorAdmin])
def listar_jugadores(yo: Yo, db: DB, archivados: bool = False) -> list[JugadorAdmin]:
    conteo = dict(
        db.execute(select(Inscripcion.jugador_id, func.count()).group_by(Inscripcion.jugador_id)).all()
    )
    consulta = select(Jugador).order_by(func.lower(Jugador.apodo))
    if not archivados:
        consulta = consulta.where(Jugador.archivado.is_(False))
    return [jugador_admin(db, j, conteo.get(j.id, 0)) for j in db.scalars(consulta).unique()]


@router.post("/jugadores", response_model=JugadorAdmin, status_code=201)
def crear_jugador(datos: JugadorNuevo, yo: Yo, db: DB) -> JugadorAdmin:
    j = jugadores.crear_jugador(db, datos)
    auditar(db, yo, "crear", "jugador", j.id, f"Jugador creado: {j.apodo}")
    db.commit()
    return jugador_admin(db, j)


@router.patch("/jugadores/{jugador_id}", response_model=JugadorAdmin)
def editar_jugador(jugador_id: int, datos: JugadorCambio, yo: Yo, db: DB) -> JugadorAdmin:
    j = db.get(Jugador, jugador_id)
    if j is None:
        raise NoEncontrado("Jugador")
    cambios = datos.model_dump(exclude_unset=True)
    if cambios.get("slug") and slug_unico(db, Jugador, cambios["slug"], excluir_id=j.id) != cambios["slug"]:
        raise Conflicto("Ya hay otro jugador con esa dirección.")
    if cambios.get("personaje_id") is not None and db.get(Personaje, cambios["personaje_id"]) is None:
        raise Invalido("El personaje no existe.")
    for campo, valor in cambios.items():
        if campo in ("apodo", "slug", "mostrar_foto", "archivado") and valor is None:
            continue
        setattr(j, campo, valor)
    tocar_por_jugador(db, j.id)
    db.commit()
    return jugador_admin(db, j)


@router.delete("/jugadores/{jugador_id}", status_code=204)
def borrar_jugador(jugador_id: int, yo: Yo, db: DB) -> None:
    jugadores.borrar_jugador(db, jugador_id)
    auditar(db, yo, "borrar", "jugador", jugador_id, "Jugador borrado")
    db.commit()


@router.post("/jugadores/{jugador_id}/fusionar", response_model=JugadorAdmin)
def fusionar(jugador_id: int, datos: Fusionar, yo: Yo, db: DB) -> JugadorAdmin:
    j = jugadores.fusionar(db, jugador_id, datos.otro_id)
    auditar(db, yo, "fusionar", "jugador", j.id, f"Fusionado el jugador {datos.otro_id} en {j.apodo}")
    db.commit()
    return jugador_admin(db, j)


@router.post("/jugadores/{jugador_id}/foto", response_model=JugadorAdmin)
async def subir_foto(
    jugador_id: int,
    yo: Yo,
    db: DB,
    archivo: UploadFile = File(...),
    x: Recorte = None,
    y: Recorte = None,
    ancho: Recorte = None,
    alto: Recorte = None,
) -> JugadorAdmin:
    j = db.get(Jugador, jugador_id)
    if j is None:
        raise NoEncontrado("Jugador")
    m = media.procesar(db, await _leer(archivo), "jugador", _recorte(x, y, ancho, alto), archivo.filename)
    j.foto = m
    tocar_por_jugador(db, j.id)
    auditar(db, yo, "foto", "jugador", j.id, f"Foto actualizada: {j.apodo}")
    db.commit()
    return jugador_admin(db, j)


@router.delete("/jugadores/{jugador_id}/foto", response_model=JugadorAdmin)
def quitar_foto(jugador_id: int, yo: Yo, db: DB) -> JugadorAdmin:
    j = db.get(Jugador, jugador_id)
    if j is None:
        raise NoEncontrado("Jugador")
    j.foto = None
    tocar_por_jugador(db, j.id)
    db.commit()
    return jugador_admin(db, j)


# ── personajes ──────────────────────────────────────────────────────────────
def personaje_admin(db: DB, p: Personaje) -> PersonajeAdmin:
    base = svc.personaje_publico(p)
    assert base is not None
    return PersonajeAdmin(
        **base.model_dump(), alias=p.alias or [], activo=p.activo, usos=jugadores.uso_personaje(db, p.id)
    )


@router.get("/personajes", response_model=list[PersonajeAdmin])
def listar_personajes(yo: Yo, db: DB) -> list[PersonajeAdmin]:
    return [personaje_admin(db, p) for p in db.scalars(select(Personaje).order_by(Personaje.nombre)).unique()]


@router.post("/personajes", response_model=PersonajeAdmin, status_code=201)
def crear_personaje(datos: PersonajeNuevo, yo: Yo, db: DB) -> PersonajeAdmin:
    p = Personaje(slug=slug_unico(db, Personaje, datos.nombre), nombre=datos.nombre, alias=datos.alias)
    db.add(p)
    db.flush()
    auditar(db, yo, "crear", "personaje", p.id, f"Personaje creado: {p.nombre}")
    db.commit()
    return personaje_admin(db, p)


@router.patch("/personajes/{personaje_id}", response_model=PersonajeAdmin)
def editar_personaje(personaje_id: int, datos: PersonajeCambio, yo: Yo, db: DB) -> PersonajeAdmin:
    p = db.get(Personaje, personaje_id)
    if p is None:
        raise NoEncontrado("Personaje")
    for campo, valor in datos.model_dump(exclude_unset=True).items():
        if valor is not None:
            setattr(p, campo, valor)
    tocar_todos(db)
    db.commit()
    return personaje_admin(db, p)


@router.post("/personajes/{personaje_id}/imagen", response_model=PersonajeAdmin)
async def imagen_personaje(
    personaje_id: int,
    yo: Yo,
    db: DB,
    archivo: UploadFile = File(...),
    x: Recorte = None,
    y: Recorte = None,
    ancho: Recorte = None,
    alto: Recorte = None,
) -> PersonajeAdmin:
    p = db.get(Personaje, personaje_id)
    if p is None:
        raise NoEncontrado("Personaje")
    m = media.procesar(db, await _leer(archivo), "personaje", _recorte(x, y, ancho, alto), archivo.filename)
    p.media = m
    tocar_todos(db)
    auditar(db, yo, "imagen", "personaje", p.id, f"Imagen de {p.nombre} actualizada")
    db.commit()
    return personaje_admin(db, p)


@router.delete("/personajes/{personaje_id}", status_code=204)
def borrar_personaje(personaje_id: int, yo: Yo, db: DB) -> None:
    p = db.get(Personaje, personaje_id)
    if p is None:
        raise NoEncontrado("Personaje")
    if jugadores.uso_personaje(db, p.id):
        raise Conflicto("El personaje está en uso. Desactívalo en lugar de borrarlo.")
    db.delete(p)
    db.commit()


# ── sistema ─────────────────────────────────────────────────────────────────
@router.get("/sitio", response_model=Sitio)
def ver_sitio(yo: Yo, db: DB) -> Sitio:
    return sitio_actual(db)


@router.put("/sitio", response_model=Sitio)
def editar_sitio(datos: SitioCambio, yo: Yo, db: DB) -> Sitio:
    actual = sitio_actual(db).model_dump()
    nuevo = Sitio.model_validate(
        actual | {k: v for k, v in datos.model_dump(exclude_unset=True).items() if v is not None}
    )
    fila = db.get(Ajuste, "sitio")
    if fila is None:
        db.add(Ajuste(clave="sitio", valor=nuevo.model_dump()))
    else:
        fila.valor = nuevo.model_dump()
    tocar_todos(db)
    auditar(db, yo, "editar", "sitio", None, "Ajustes del sitio editados")
    db.commit()
    return nuevo


@router.get("/respaldos", response_model=list[Respaldo])
def listar_respaldos(yo: Yo) -> list[Respaldo]:
    return [Respaldo(**r) for r in respaldos.listar()]


@router.post("/respaldos", response_model=Respaldo, status_code=201)
def crear_respaldo(yo: Yo, db: DB) -> Respaldo:
    f = respaldos.crear("manual")
    auditar(db, yo, "respaldo", "sistema", None, f"Respaldo creado: {f.name}")
    db.commit()
    return next(Respaldo(**r) for r in respaldos.listar() if r["nombre"] == f.name)


@router.get("/respaldos/{nombre}")
def descargar_respaldo(nombre: str, yo: Yo) -> FileResponse:
    return FileResponse(respaldos.ruta(nombre), filename=nombre, media_type="application/vnd.sqlite3")


@router.delete("/respaldos/{nombre}", status_code=204)
def borrar_respaldo(nombre: str, yo: Yo) -> None:
    respaldos.borrar(nombre)


@router.get("/host")
def host(request: Request, yo: Yo) -> dict[str, str]:
    return {"host": host_de(request), "publico": ajustes().url_publica}
