"""Contraseñas, tokens, credenciales aleatorias y límite de intentos de inicio de sesión."""

from __future__ import annotations

import hashlib
import secrets
import string
import threading
import time
from dataclasses import dataclass, field

import pyotp
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

_hasher = PasswordHasher()
_HASH_FALSO = _hasher.hash(secrets.token_urlsafe(24))

ALFABETO_CLAVE = string.ascii_letters + string.digits + "-_.!@#%+="
PALABRAS_USUARIO = (
    "kame",
    "goku",
    "vegeta",
    "senzu",
    "nimbus",
    "capsula",
    "kaioken",
    "namek",
    "zenkai",
    "shenlong",
    "saiyan",
    "ki",
    "genki",
    "radar",
    "roshi",
    "bulma",
    "dende",
    "fusion",
    "majin",
    "kaio",
)


def hashear(clave: str) -> str:
    return _hasher.hash(clave)


def verificar(hash_guardado: str | None, clave: str) -> bool:
    """Verifica en tiempo similar exista o no el usuario (evita enumerar usuarios)."""
    try:
        return _hasher.verify(hash_guardado or _HASH_FALSO, clave) and hash_guardado is not None
    except VerifyMismatchError, VerificationError, InvalidHashError:
        return False


def necesita_rehash(hash_guardado: str) -> bool:
    return _hasher.check_needs_rehash(hash_guardado)


def clave_aleatoria(largo: int = 24) -> str:
    while True:
        clave = "".join(secrets.choice(ALFABETO_CLAVE) for _ in range(largo))
        if (
            any(c.islower() for c in clave)
            and any(c.isupper() for c in clave)
            and any(c.isdigit() for c in clave)
            and any(not c.isalnum() for c in clave)
        ):
            return clave


def usuario_aleatorio() -> str:
    return f"{secrets.choice(PALABRAS_USUARIO)}-{secrets.choice(PALABRAS_USUARIO)}-{secrets.randbelow(9000) + 1000}"


def validar_clave_nueva(clave: str) -> str | None:
    if len(clave) < 12:
        return "La contraseña debe tener al menos 12 caracteres."
    if len(set(clave)) < 6:
        return "La contraseña es demasiado repetitiva."
    return None


def token() -> str:
    return secrets.token_urlsafe(32)


def hash_token(valor: str) -> str:
    return hashlib.sha256(valor.encode()).hexdigest()


def totp_secreto() -> str:
    return pyotp.random_base32()


def totp_valido(secreto: str | None, codigo: str | None) -> bool:
    if not secreto or not codigo:
        return False
    return pyotp.TOTP(secreto).verify(codigo.replace(" ", ""), valid_window=1)


def totp_uri(secreto: str, usuario: str) -> str:
    return pyotp.TOTP(secreto).provisioning_uri(name=usuario, issuer_name="Torneo BT3")


@dataclass
class _Registro:
    fallos: list[float] = field(default_factory=list)
    bloqueado_hasta: float = 0.0
    nivel: int = 0


class LimiteIntentos:
    """Bloqueo progresivo por IP y por usuario: 5 fallos en 15 minutos bloquean 30 s, luego 1, 2, 4 min…"""

    VENTANA = 15 * 60
    PERMITIDOS = 5
    BASE = 30
    MAXIMO = 60 * 60

    def __init__(self) -> None:
        self._datos: dict[str, _Registro] = {}
        self._lock = threading.Lock()

    def espera(self, *claves: str) -> int:
        ahora = time.monotonic()
        with self._lock:
            restante = 0.0
            for clave in claves:
                r = self._datos.get(clave)
                if r and r.bloqueado_hasta > ahora:
                    restante = max(restante, r.bloqueado_hasta - ahora)
            return int(restante) + (1 if restante else 0)

    def fallo(self, *claves: str) -> None:
        ahora = time.monotonic()
        with self._lock:
            for clave in claves:
                r = self._datos.setdefault(clave, _Registro())
                r.fallos = [t for t in r.fallos if ahora - t < self.VENTANA] + [ahora]
                if len(r.fallos) >= self.PERMITIDOS:
                    r.bloqueado_hasta = ahora + min(self.MAXIMO, self.BASE * (2**r.nivel))
                    r.nivel += 1
                    r.fallos = []

    def exito(self, *claves: str) -> None:
        with self._lock:
            for clave in claves:
                self._datos.pop(clave, None)

    def limpiar(self) -> None:
        with self._lock:
            self._datos.clear()


limite_login = LimiteIntentos()

# Códigos de invitación inexistentes: más holgado que el login, pero frena a quien adivina códigos.
limite_invitaciones = LimiteIntentos()
limite_invitaciones.PERMITIDOS = 15
