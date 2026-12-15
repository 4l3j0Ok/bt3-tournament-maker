"""Subida y procesamiento de imágenes: se validan, se recortan y se recodifican a WebP.

Recodificar descarta metadatos (EXIF, GPS) y cualquier contenido ajeno a la imagen.
"""

from __future__ import annotations

import hashlib
import io
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageOps, UnidentifiedImageError
from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import ajustes
from .modelos import Media

Image.MAX_IMAGE_PIXELS = 60_000_000
FORMATOS = {"JPEG", "PNG", "WEBP", "GIF", "AVIF", "MPO"}

PERFILES: dict[str, dict] = {
    "jugador": {"anchos": [96, 256, 512], "cuadrado": True},
    "personaje": {"anchos": [300, 600, 900], "cuadrado": False},
    "portada": {"anchos": [1280, 1920, 2880, 3840], "cuadrado": False},
}


class ErrorImagen(ValueError):
    pass


@dataclass
class Recorte:
    x: float
    y: float
    ancho: float
    alto: float


def _abrir(datos: bytes) -> Image.Image:
    limite = ajustes().max_subida_mb * 1024 * 1024
    if len(datos) > limite:
        raise ErrorImagen(f"La imagen pesa más de {ajustes().max_subida_mb} MB.")
    try:
        img = Image.open(io.BytesIO(datos))
        if img.format not in FORMATOS:
            raise ErrorImagen("Formato no admitido. Usa JPG, PNG, WebP, AVIF o GIF.")
        img.load()
    except Image.DecompressionBombError as e:
        raise ErrorImagen("La imagen es demasiado grande.") from e
    except (UnidentifiedImageError, OSError, SyntaxError) as e:
        raise ErrorImagen("El archivo no es una imagen válida.") from e
    img = ImageOps.exif_transpose(img)
    tiene_alfa = img.mode in ("RGBA", "LA", "PA") or (img.mode == "P" and "transparency" in img.info)
    return img.convert("RGBA" if tiene_alfa else "RGB")


def procesar(
    db: Session, datos: bytes, tipo: str, recorte: Recorte | None = None, nombre: str | None = None
) -> Media:
    perfil = PERFILES[tipo]
    huella = hashlib.sha256(datos + f"|{tipo}|{recorte}".encode()).hexdigest()
    existente = db.scalar(select(Media).where(Media.sha256 == huella, Media.tipo == tipo))
    if existente and _archivos_presentes(existente):
        return existente

    img = _abrir(datos)
    if recorte:
        x = max(0, min(img.width - 1, round(recorte.x)))
        y = max(0, min(img.height - 1, round(recorte.y)))
        ancho = max(1, min(img.width - x, round(recorte.ancho)))
        alto = max(1, min(img.height - y, round(recorte.alto)))
        img = img.crop((x, y, x + ancho, y + alto))
    if perfil["cuadrado"] and img.width != img.height:
        lado = min(img.width, img.height)
        img = ImageOps.fit(img, (lado, lado), Image.Resampling.LANCZOS, centering=(0.5, 0.4))
    if img.width < 64 or img.height < 64:
        raise ErrorImagen("La imagen es demasiado chica (mínimo 64 px).")

    carpeta = ajustes().media / huella[:2]
    carpeta.mkdir(parents=True, exist_ok=True)
    anchos = sorted({min(a, img.width) for a in perfil["anchos"]})
    variantes: dict[str, str] = {}
    for ancho in anchos:
        alto = round(img.height * ancho / img.width)
        version = img if ancho == img.width else img.resize((ancho, alto), Image.Resampling.LANCZOS)
        ruta = carpeta / f"{huella}-{ancho}.webp"
        version.save(ruta, "WEBP", quality=86, method=6, alpha_quality=95)
        variantes[str(ancho)] = f"{huella[:2]}/{ruta.name}"
    mayor = anchos[-1]
    media = existente or Media(sha256=huella, tipo=tipo)
    media.ancho = mayor
    media.alto = round(img.height * mayor / img.width)
    media.variantes = variantes
    media.nombre_original = (nombre or "")[:255] or None
    db.add(media)
    db.flush()
    return media


def procesar_archivo(db: Session, ruta: Path, tipo: str) -> Media:
    return procesar(db, ruta.read_bytes(), tipo, nombre=ruta.name)


def _archivos_presentes(media: Media) -> bool:
    return all((ajustes().media / r).exists() for r in media.variantes.values())


def url(ruta: str) -> str:
    return f"/media/{ruta}"


def imagen(media: Media | None) -> dict | None:
    if not media or not media.variantes:
        return None
    pares = sorted(((int(a), r) for a, r in media.variantes.items()), key=lambda x: x[0])
    return {
        "url": url(pares[-1][1]),
        "srcset": ", ".join(f"{url(r)} {a}w" for a, r in pares),
        "ancho": media.ancho,
        "alto": media.alto,
        "miniatura": url(pares[0][1]),
    }
