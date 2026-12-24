"""Imagen Open Graph de las invitaciones: 1200×630, con el logo, el fondo del torneo y los textos."""

from __future__ import annotations

import functools
import re
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from PIL import Image, ImageDraw, ImageFont, ImageOps

ANCHO, ALTO = 1200, 630
E = 2  # se dibuja al doble y se reduce: bordes suaves
PESO_MAXIMO = 280 * 1024  # WhatsApp descarta previsualizaciones muy pesadas

RECURSOS = Path(__file__).resolve().parents[1] / "semillas"
FUENTES = RECURSOS / "fuentes"
FONDO_DEFECTO = RECURSOS / "fondo-invitacion.jpg"

TINTA = (7, 10, 23)
KI = (255, 106, 19)
KI_CLARO = (255, 154, 69)
ORO = (255, 197, 58)
TEXTO = (238, 241, 251)
SUAVE = (196, 204, 232)
APAGADO = (152, 162, 198)

DISPLAY = "BarlowCondensed-ExtraBoldItalic.ttf"
DISPLAY_2 = "BarlowCondensed-BoldItalic.ttf"
ETIQUETA = "Barlow-SemiBold.ttf"
CUERPO = "Barlow-Medium.ttf"

DIAS = ("LUN", "MAR", "MIÉ", "JUE", "VIE", "SÁB", "DOM")
MESES = ("ENE", "FEB", "MAR", "ABR", "MAY", "JUN", "JUL", "AGO", "SEP", "OCT", "NOV", "DIC")


@dataclass
class DatosInvitacion:
    marca: str
    titulo: str
    organizador: str
    destinatario: str = ""
    fecha: datetime | None = None
    zona: str = "America/Argentina/Buenos_Aires"
    lugar: str | None = None
    fondo: Path | None = None


def limpiar(texto: str | None, largo: int) -> str:
    """Una sola línea, sin caracteres de control."""
    base = re.sub(r"[\x00-\x1f\x7f]+", " ", texto or "")
    return re.sub(r"\s+", " ", base).strip()[:largo]


@functools.cache
def _fuente(archivo: str, px: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(FUENTES / archivo), px)


def _ajustar(
    archivo: str, texto: str, px: int, ancho_max: float, minimo: float = 0.5
) -> tuple[ImageFont.FreeTypeFont, str]:
    """Achica la letra hasta que el texto entre; si aun así no entra, lo corta con «…»."""
    tam = px
    while tam >= int(px * minimo):
        fuente = _fuente(archivo, tam)
        if fuente.getlength(texto) <= ancho_max:
            return fuente, texto
        tam -= 2
    fuente = _fuente(archivo, int(px * minimo))
    corto = texto
    while corto and fuente.getlength(corto + "…") > ancho_max:
        corto = corto[:-1]
    return fuente, corto.rstrip() + "…"


def _espaciado(
    dib: ImageDraw.ImageDraw,
    x: float,
    y: float,
    texto: str,
    fuente: ImageFont.FreeTypeFont,
    color: tuple[int, ...],
    tracking: float,
    anchor: str = "ls",
) -> float:
    """Texto con separación entre letras. Devuelve la x final."""
    for letra in texto:
        dib.text((x, y), letra, font=fuente, fill=color, anchor=anchor)
        x += fuente.getlength(letra) + tracking
    return x - tracking


def _grad_x(ancho: int, alto: int, c1: tuple[int, int, int], c2: tuple[int, int, int]) -> Image.Image:
    base = Image.linear_gradient("L").transpose(Image.Transpose.ROTATE_90)  # izquierda = 0, derecha = 255
    return ImageOps.colorize(base.resize((max(ancho, 1), max(alto, 1)), Image.Resampling.BILINEAR), c1, c2)


def _mascara(ancho: int, alto: int, eje: str, curva) -> Image.Image:
    base = Image.linear_gradient("L")  # arriba = 0, abajo = 255
    if eje == "x":
        base = base.transpose(Image.Transpose.ROTATE_90)
    tabla = [round(max(0.0, min(1.0, curva(v / 255))) * 255) for v in range(256)]
    return base.point(tabla).resize((ancho, alto), Image.Resampling.BILINEAR)


def _suave(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return t * t * (3 - 2 * t)


def _cubrir(fondo: Image.Image, ancho: int, alto: int, foco: tuple[float, float]) -> Image.Image:
    escala = max(ancho / fondo.width, alto / fondo.height)
    nuevo = fondo.resize(
        (round(fondo.width * escala) + 1, round(fondo.height * escala) + 1), Image.Resampling.LANCZOS
    )
    x = round((nuevo.width - ancho) * foco[0])
    y = round((nuevo.height - alto) * foco[1])
    return nuevo.crop((x, y, x + ancho, y + alto))


def _texto_degradado(
    lienzo: Image.Image, x: int, y: int, texto: str, fuente: ImageFont.FreeTypeFont, c1, c2
) -> None:
    izq, arr, der, aba = fuente.getbbox(texto, anchor="ls")
    margen = 4
    w, h = der - izq + margen * 2, aba - arr + margen * 2
    mascara = Image.new("L", (w, h), 0)
    ImageDraw.Draw(mascara).text((margen - izq, margen - arr), texto, font=fuente, fill=255, anchor="ls")
    lienzo.paste(_grad_x(w, h, c1, c2), (x + izq - margen, y + arr - margen), mascara)


def _logo(lienzo: Image.Image, x: int, y: int, marca: str, alto: int) -> int:
    """Logo del sitio: paralelogramo naranja con la marca y «TORNEO» al lado. Devuelve la x final."""
    dib = ImageDraw.Draw(lienzo)
    fuente = _fuente(DISPLAY, round(alto * 0.9))
    relleno = round(alto * 0.3)
    inclinacion = round(alto * 0.25)
    ancho = round(fuente.getlength(marca)) + relleno * 2
    mascara = Image.new("L", (ancho + inclinacion, alto), 0)
    ImageDraw.Draw(mascara).polygon(
        [(inclinacion, 0), (ancho + inclinacion, 0), (ancho, alto), (0, alto)], fill=255
    )
    lienzo.paste(_grad_x(ancho + inclinacion, alto, KI, KI_CLARO), (x, y), mascara)
    dib.text(
        (x + inclinacion / 2 + relleno, y + alto * 0.54), marca, font=fuente, fill=(26, 10, 0), anchor="lm"
    )
    f2 = _fuente(DISPLAY_2, round(alto * 0.66))
    return round(
        _espaciado(
            dib,
            x + ancho + inclinacion + alto * 0.34,
            y + alto * 0.54,
            "TORNEO",
            f2,
            TEXTO,
            alto * 0.1,
            anchor="lm",
        )
    )


def _cuando(d: DatosInvitacion) -> str:
    partes: list[str] = []
    if d.fecha:
        try:
            zona = ZoneInfo(d.zona)
        except Exception:
            zona = ZoneInfo("UTC")
        local = d.fecha.astimezone(zona)
        partes.append(f"{DIAS[local.weekday()]} {local.day} {MESES[local.month - 1]} · {local:%H:%M} H")
    else:
        partes.append("FECHA POR CONFIRMAR")
    if d.lugar:
        partes.append(limpiar(d.lugar, 60).upper())
    return "  ·  ".join(partes)


def componer(d: DatosInvitacion) -> Image.Image:
    def s(v: float) -> int:
        return round(v * E)

    ancho, alto = s(ANCHO), s(ALTO)
    with Image.open(d.fondo or FONDO_DEFECTO) as original:
        original.draft("RGB", (ancho * 2, alto * 2))
        lienzo = _cubrir(original.convert("RGB"), ancho, alto, foco=(0.5, 0.3))

    # Capas para que el texto se lea: oscuro a la izquierda y abajo, y un velo parejo.
    tinta = Image.new("RGB", (ancho, alto), TINTA)
    lienzo.paste(tinta, (0, 0), Image.new("L", (ancho, alto), 40))
    lienzo.paste(tinta, (0, 0), _mascara(ancho, alto, "x", lambda t: 0.95 * (1 - _suave((t - 0.28) / 0.46))))
    lienzo.paste(tinta, (0, 0), _mascara(ancho, alto, "y", lambda t: 0.9 * _suave((t - 0.58) / 0.42)))

    dib = ImageDraw.Draw(lienzo)
    margen = s(64)
    ancho_texto = s(690)

    _logo(lienzo, margen, s(46), limpiar(d.marca, 12).upper() or "BT3", s(58))

    # Para quién es
    para = limpiar(d.destinatario, 60).upper()
    if para:
        etiqueta_para = _fuente(ETIQUETA, s(20))
        x = _espaciado(dib, margen, s(150), "INVITACIÓN PERSONAL PARA", etiqueta_para, KI_CLARO, s(3.2))
        fuente, texto = _ajustar(DISPLAY, para, s(34), ancho - margen - (x + s(14)) - s(40), minimo=0.5)
        dib.text((x + s(14), s(151)), texto, font=fuente, fill=TEXTO, anchor="ls")

    # Titular
    fuente, texto = _ajustar(DISPLAY, "ESTÁS INVITADO", s(118), ancho_texto)
    dib.text((margen, s(262)), texto, font=fuente, fill=TEXTO, anchor="ls")
    fuente, texto = _ajustar(DISPLAY, "A UN NUEVO TORNEO", s(70), ancho_texto)
    _texto_degradado(lienzo, margen, s(332), texto, fuente, KI, ORO)

    # Torneo y fecha
    dib.rectangle((margen, s(362), margen + s(56), s(367)), fill=KI)
    fuente, texto = _ajustar(DISPLAY, limpiar(d.titulo, 90).upper(), s(50), ancho_texto, minimo=0.6)
    dib.text((margen, s(416)), texto, font=fuente, fill=TEXTO, anchor="ls")
    fuente, texto = _ajustar(CUERPO, _cuando(d), s(25), ancho_texto, minimo=0.7)
    dib.text((margen, s(454)), texto, font=fuente, fill=SUAVE, anchor="ls")

    # Pie
    dib.line((margen, s(516), ancho - margen, s(516)), fill=(64, 72, 108), width=s(1.5))
    etiqueta = _fuente(ETIQUETA, s(19))
    x = _espaciado(dib, margen, s(572), "ORGANIZADO POR", etiqueta, APAGADO, s(3.2))
    nombre = limpiar(d.organizador, 60).upper()
    fuente, texto = _ajustar(DISPLAY, nombre, s(40), ancho - margen - (x + s(18)), minimo=0.55)
    dib.text((x + s(18), s(573)), texto, font=fuente, fill=TEXTO, anchor="ls")

    return lienzo.resize((ANCHO, ALTO), Image.Resampling.LANCZOS)


def generar(d: DatosInvitacion, destino: Path) -> int:
    """Guarda la imagen como JPEG y devuelve su peso en bytes."""
    imagen = componer(d)
    destino.parent.mkdir(parents=True, exist_ok=True)
    calidad = 90
    while True:
        imagen.save(destino, "JPEG", quality=calidad, optimize=True, subsampling=0 if calidad >= 86 else 2)
        peso = destino.stat().st_size
        if peso <= PESO_MAXIMO or calidad <= 64:
            return peso
        calidad -= 6
