"""Datos iniciales: personajes, primer administrador e importación del YAML antiguo."""

from __future__ import annotations

import logging
from datetime import datetime
from pathlib import Path

import yaml
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import media
from ..modelos import Admin, Etapa, Grupo, Inscripcion, Jugador, Partido, Personaje, Torneo
from ..motor import validar_config
from ..motor.generar import generar_eliminacion, generar_grupo, primera_ronda_por_semillas
from ..seguridad import clave_aleatoria, hashear, usuario_aleatorio
from .comun import slug_unico

log = logging.getLogger("bt3")
SEMILLAS = Path(__file__).resolve().parents[1] / "semillas"

PERSONAJES = {
    "goku": ("Goku", ["kakarotto", "kakaroto", "son-goku"]),
    "vegeta": ("Vegeta", []),
    "gohan": ("Gohan", []),
    "piccolo": ("Piccolo", []),
    "trunks": ("Trunks", ["future-trunks", "trunks-del-futuro"]),
    "freezer": ("Freezer", ["frieza", "freeza"]),
    "cell": ("Cell", ["perfect-cell"]),
    "majin-buu": ("Majin Buu", ["buu", "majin-boo"]),
    "krilin": ("Krilin", ["krillin"]),
    "gotenks": ("Gotenks", []),
    "broly": ("Broly", []),
    "bardock": ("Bardock", []),
    "androide-18": ("Androide 18", ["android-18", "c18"]),
    "ten-shin-han": ("Ten Shin Han", ["tien", "tenshinhan", "tien-shinhan", "ten-shinhan"]),
    "yamcha": ("Yamcha", []),
    "nappa": ("Nappa", []),
}


def sembrar_personajes(db: Session) -> int:
    if db.scalar(select(func.count()).select_from(Personaje)):
        return 0
    n = 0
    for slug, (nombre, alias) in PERSONAJES.items():
        archivo = SEMILLAS / "personajes" / f"{slug}.webp"
        m = media.procesar_archivo(db, archivo, "personaje") if archivo.exists() else None
        db.add(Personaje(slug=slug, nombre=nombre, alias=alias, media_id=m.id if m else None))
        n += 1
    db.flush()
    return n


def crear_admin(db: Session, usuario: str | None = None, clave: str | None = None) -> tuple[str, str]:
    usuario = usuario or usuario_aleatorio()
    clave = clave or clave_aleatoria()
    existente = db.scalar(select(Admin).where(Admin.usuario == usuario))
    if existente:
        existente.hash = hashear(clave)
    else:
        db.add(Admin(usuario=usuario, hash=hashear(clave)))
    db.flush()
    return usuario, clave


def anunciar_credenciales(usuario: str, clave: str) -> None:
    marco = "═" * 60
    texto = (
        f"\n{marco}\n  ACCESO AL PANEL DE ADMINISTRACIÓN (se muestra una sola vez)\n"
        f"  Usuario:     {usuario}\n  Contraseña:  {clave}\n"
        "  Cámbiala desde el panel en Ajustes > Cuenta.\n"
        f"  Si la pierdes: python -m app.cli restablecer-clave\n{marco}\n"
    )
    print(texto, flush=True)


def asegurar_admin(db: Session) -> None:
    if db.scalar(select(func.count()).select_from(Admin)):
        return
    usuario, clave = crear_admin(db)
    db.commit()
    anunciar_credenciales(usuario, clave)


def _fecha(valor) -> datetime | None:
    if valor is None:
        return None
    if isinstance(valor, datetime):
        return valor
    return datetime.fromisoformat(str(valor))


def importar_yaml(db: Session, ruta: Path, actual: bool = True) -> Torneo:
    """Importa el formato YAML de la versión anterior (grupos + llaves de 16)."""
    datos = yaml.safe_load(ruta.read_text(encoding="utf8"))
    info = datos["torneo"]
    formato = datos.get("formato") or {}
    from .jugadores import buscar_personaje

    t = Torneo(
        slug=slug_unico(db, Torneo, info.get("titulo") or "torneo"),
        titulo=info.get("titulo") or "Budokai Tenkaichi 3",
        kicker=info.get("kicker") or "Torneo de Dragon Ball Z",
        subtitulo=info.get("subtitulo"),
        estado="en_curso",
        fecha_inicio=_fecha(info.get("fechaInicio")),
        zona_horaria=info.get("zonaHoraria") or "America/Argentina/Buenos_Aires",
        lugar=info.get("lugar"),
        cupos=info.get("cupos") or 16,
        inscripcion_url=info.get("inscripcionUrl"),
        textos={},
        secciones={},
        reglas=datos.get("reglas") or [],
    )
    db.add(t)
    db.flush()
    insc: dict[str, int] = {}
    for n, p in enumerate(datos["participantes"], start=1):
        jugador = db.scalar(select(Jugador).where(Jugador.slug == p["id"]))
        personaje = buscar_personaje(db, p.get("personaje"))
        if jugador is None:
            jugador = Jugador(
                slug=slug_unico(db, Jugador, p["id"]),
                apodo=p["nombre"],
                bio=p.get("bio"),
                personaje_id=personaje.id if personaje else None,
            )
            db.add(jugador)
            db.flush()
        i = Inscripcion(
            torneo_id=t.id, jugador_id=jugador.id, personaje_id=personaje.id if personaje else None, semilla=n
        )
        db.add(i)
        db.flush()
        insc[p["id"]] = i.id

    cfg_g = validar_config(
        "grupos",
        {
            "grupos": len(datos.get("grupos") or []) or 1,
            "avanzan": 0,
            "mejor_de": formato.get("mejorDeGrupos", 3),
            "sorteo": "manual",
        },
    )
    grupos = Etapa(
        torneo_id=t.id, orden=1, tipo="grupos", nombre="Fase de grupos", config=cfg_g, generada=True
    )
    db.add(grupos)
    db.flush()
    por_par = {}
    for r in datos.get("resultadosGrupos") or []:
        por_par[frozenset((insc[r["a"]], insc[r["b"]]))] = r
    for gi, g in enumerate(datos.get("grupos") or []):
        miembros = [{"i": insc[x]} for x in g["participantes"]]
        grupo = Grupo(etapa_id=grupos.id, nombre=g["nombre"], orden=gi, miembros=miembros)
        db.add(grupo)
        db.flush()
        for pn in generar_grupo(gi, miembros, cfg_g):
            a, b = pn.fuente_a["i"], pn.fuente_b["i"]
            r = por_par.get(frozenset((a, b)), {})
            pa = pb = None
            if "puntaje" in r:
                x, y = r["puntaje"]
                pa, pb = (x, y) if insc[r["a"]] == a else (y, x)
            db.add(
                Partido(
                    etapa_id=grupos.id,
                    grupo_id=grupo.id,
                    clave=pn.clave,
                    llave=pn.llave,
                    ronda=pn.ronda,
                    orden=pn.orden,
                    fuente_a=pn.fuente_a,
                    fuente_b=pn.fuente_b,
                    mejor_de=pn.mejor_de,
                    puntos_a=pa,
                    puntos_b=pb,
                    fecha=_fecha(r.get("fecha")),
                )
            )

    cfg_l = validar_config(
        "eliminacion",
        {
            "mejor_de": formato.get("mejorDeLlaves", 3),
            "mejor_de_final": formato.get("mejorDeFinal", 5),
            "semillas_manuales": [insc[x] for x in datos.get("semillasManuales") or []],
        },
    )
    llaves = Etapa(torneo_id=t.id, orden=2, tipo="eliminacion", nombre="Llaves", config=cfg_l, generada=True)
    db.add(llaves)
    db.flush()
    cantidad = sum(len(g["participantes"]) for g in datos.get("grupos") or [])
    equivalencia = {"octavos": 1, "cuartos": 2, "semifinal": 3}
    resultados = {}
    for clave, r in (datos.get("llaves") or {}).items():
        nombre, _, num = clave.partition("-")
        rondas = cantidad.bit_length() - 1
        resultados[f"W{rondas}-1" if clave == "final" else f"W{equivalencia.get(nombre, 0)}-{num}"] = r
    for pn in generar_eliminacion(
        primera_ronda_por_semillas([{"s": k} for k in range(1, cantidad + 1)]), cfg_l
    ):
        r = resultados.get(pn.clave, {})
        pa, pb = r.get("puntaje", (None, None))
        db.add(
            Partido(
                etapa_id=llaves.id,
                clave=pn.clave,
                llave=pn.llave,
                ronda=pn.ronda,
                orden=pn.orden,
                fuente_a=pn.fuente_a,
                fuente_b=pn.fuente_b,
                mejor_de=pn.mejor_de,
                puntos_a=pa,
                puntos_b=pb,
                fecha=_fecha(r.get("fecha")),
            )
        )
    db.flush()
    if actual:
        from .torneos import marcar_actual

        marcar_actual(db, t.id)
    return t


def sembrar_ejemplo(db: Session) -> Torneo | None:
    if db.scalar(select(func.count()).select_from(Torneo)):
        return None
    t = importar_yaml(db, SEMILLAS / "ejemplo.yaml")
    db.commit()
    log.info("Se importó el torneo de ejemplo «%s».", t.titulo)
    return t
