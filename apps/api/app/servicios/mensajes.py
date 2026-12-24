"""Textos para compartir (WhatsApp) y calendario .ics."""

from __future__ import annotations

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from ..esquemas import EstadoPublico
from ..motor.salida import Partido

DIAS = ("lun", "mar", "mié", "jue", "vie", "sáb", "dom")


def _hora(fecha: datetime | None, zona: str) -> str:
    if fecha is None:
        return "a confirmar"
    local = fecha.astimezone(ZoneInfo(zona))
    return f"{DIAS[local.weekday()]} {local.day}/{local.month} {local:%H:%M}"


def _cruce(e: EstadoPublico, p: Partido, con_resultado: bool) -> str:
    nombres = {x.id: x.nombre for x in e.participantes}
    a = nombres.get(p.a.jugador or -1, p.a.origen or "?")
    b = nombres.get(p.b.jugador or -1, p.b.origen or "?")
    if con_resultado:
        if p.estado == "wo":
            ganador = a if p.a.gano else b
            return f"{a} vs {b}: W.O. para *{ganador}*"
        if p.a.gano:
            return f"*{a}* {p.a.puntaje}-{p.b.puntaje} {b}"
        return f"{a} {p.a.puntaje}-{p.b.puntaje} *{b}*"
    return f"{a} vs {b}"


def whatsapp(e: EstadoPublico, tipo: str, url: str | None) -> str:
    por_id = {p.id: p for p in e.partidos}
    t = e.torneo
    lineas = [f"*{t.kicker} · {t.titulo}*", ""]
    if tipo == "resultados":
        lineas.append("🔥 *Últimos resultados*")
        for pid in e.recientes[:10]:
            p = por_id[pid]
            lineas.append(f"• {p.titulo}: {_cruce(e, p, True)}")
        if not e.recientes:
            lineas.append("Todavía no hay resultados.")
    elif tipo == "tabla":
        nombres = {x.id: x.nombre for x in e.participantes}
        for etapa in e.etapas:
            if etapa.estado == "pendiente":
                continue
            for g in etapa.grupos:
                lineas.append(f"📊 *Grupo {g.nombre}*")
                lineas += [
                    f"{f.pos}. {nombres.get(f.jugador, '?')} · {f.pts} pts ({f.g}-{f.p})" for f in g.filas
                ]
                lineas.append("")
            if etapa.tabla:
                lineas.append(f"📊 *{etapa.nombre}*")
                lineas += [
                    f"{f.pos}. {nombres.get(f.jugador, '?')} · {f.pts} pts ({f.g}-{f.p})" for f in etapa.tabla
                ]
                lineas.append("")
    else:
        lineas.append("⚔️ *Próximos combates*")
        for pid in e.proximos[:12]:
            p = por_id[pid]
            lineas.append(f"• {_hora(p.fecha, t.zona_horaria)} · {p.titulo}: {_cruce(e, p, False)}")
        if e.por_programar:
            lineas.append(f"Y {len(e.por_programar)} combate(s) más por programar.")
        if not e.proximos and not e.por_programar:
            lineas.append("No hay combates pendientes.")
    if e.campeon:
        nombre = next((x.nombre for x in e.participantes if x.id == e.campeon), "?")
        lineas += ["", f"🏆 Campeón: *{nombre}*"]
    if url:
        lineas += ["", url]
    return "\n".join(lineas).strip()


def _esc(texto: str) -> str:
    return texto.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")


def _ics_fecha(fecha: datetime) -> str:
    return fecha.astimezone(ZoneInfo("UTC")).strftime("%Y%m%dT%H%M%SZ")


def ics(e: EstadoPublico, url: str | None, dominio: str = "bt3") -> str:
    nombres = {x.id: x.nombre for x in e.participantes}
    t = e.torneo
    lineas = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//bt3-tournament-maker//ES",
        "CALSCALE:GREGORIAN",
        f"X-WR-CALNAME:{_esc(t.titulo)}",
        f"X-WR-TIMEZONE:{t.zona_horaria}",
    ]
    marca = _ics_fecha(e.actualizado)
    for p in e.partidos:
        if not p.fecha or p.estado in ("bye", "no_necesario"):
            continue
        a = nombres.get(p.a.jugador or -1, p.a.origen or "Por definir")
        b = nombres.get(p.b.jugador or -1, p.b.origen or "Por definir")
        resumen = f"{a} vs {b} · {p.titulo}"
        if p.estado in ("jugado", "wo") and p.a.puntaje is not None:
            resumen = f"{a} {p.a.puntaje}-{p.b.puntaje} {b} · {p.titulo}"
        fin = p.fecha + timedelta(minutes=15 + 10 * p.mejor_de)
        lineas += [
            "BEGIN:VEVENT",
            f"UID:partido-{p.id}@{dominio}",
            f"DTSTAMP:{marca}",
            f"DTSTART:{_ics_fecha(p.fecha)}",
            f"DTEND:{_ics_fecha(fin)}",
            f"SUMMARY:{_esc(resumen)}",
            f"DESCRIPTION:{_esc(f'{p.etapa} · al mejor de {p.mejor_de}')}",
        ]
        if t.lugar:
            lineas.append(f"LOCATION:{_esc(t.lugar)}")
        if url:
            lineas.append(f"URL:{url}")
        lineas.append("END:VEVENT")
    lineas.append("END:VCALENDAR")
    return "\r\n".join(lineas) + "\r\n"
