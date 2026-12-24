import os
import tempfile
from collections.abc import Iterator

import pytest

_DIR = tempfile.mkdtemp(prefix="bt3-pruebas-")
os.environ["BT3_DATOS"] = _DIR
os.environ.pop("BT3_HOSTS_ADMIN", None)

from fastapi.testclient import TestClient  # noqa: E402

from app.config import ajustes  # noqa: E402
from app.db import nueva_sesion  # noqa: E402
from app.main import crear_app  # noqa: E402
from app.seguridad import limite_invitaciones, limite_login  # noqa: E402
from app.servicios.sembrar import crear_admin  # noqa: E402

USUARIO = "admin-prueba"
CLAVE = "clave-de-prueba-123"


@pytest.fixture(scope="session")
def app():
    ajustes.cache_clear()
    aplicacion = crear_app()
    with TestClient(aplicacion):
        with nueva_sesion() as db:
            crear_admin(db, USUARIO, CLAVE)
            db.commit()
        yield aplicacion


@pytest.fixture
def cliente(app) -> Iterator[TestClient]:
    limite_login.limpiar()
    limite_invitaciones.limpiar()
    with TestClient(app, base_url="http://admin.local") as c:
        yield c


@pytest.fixture
def admin(cliente: TestClient) -> TestClient:
    r = cliente.post("/api/admin/auth/login", json={"usuario": USUARIO, "clave": CLAVE})
    assert r.status_code == 200, r.text
    cliente.headers["X-CSRF-Token"] = r.json()["csrf"]
    return cliente
