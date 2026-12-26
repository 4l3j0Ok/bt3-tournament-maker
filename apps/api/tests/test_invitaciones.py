import io
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from pathlib import Path

from fastapi.testclient import TestClient
from PIL import Image

from app.config import ajustes
from app.seguridad import limite_invitaciones
from app.servicios.invitacion_imagen import ALTO, ANCHO, PESO_MAXIMO, DatosInvitacion, generar

NAVEGADOR = {"user-agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/124 Safari/537.36"}
WHATSAPP = {"user-agent": "WhatsApp/2.23.20 A"}


def _torneo(admin, titulo="Copa Invitada", **extra) -> dict:
    r = admin.post("/api/admin/torneos", json={"titulo": titulo, "plantilla": "eliminacion", **extra})
    assert r.status_code == 201, r.text
    return r.json()


def _jugador(admin, apodo: str) -> dict:
    r = admin.post("/api/admin/jugadores", json={"apodo": apodo})
    assert r.status_code == 201, r.text
    return r.json()


def _invitar(admin, t: dict, para: str, **extra) -> dict:
    cuerpo = {"destinatario": para, "organizador": "Alejo", **extra}
    r = admin.post(f"/api/admin/torneos/{t['id']}/invitaciones", json=cuerpo)
    assert r.status_code == 201, r.text
    return r.json()


def _ver(admin, inv: dict, **cabeceras) -> dict:
    r = admin.get(f"/api/public/invitaciones/{inv['token']}", headers=cabeceras or WHATSAPP)
    assert r.status_code == 200, r.text
    return r.json()


def _aceptar(admin, inv: dict, foto: bytes | None = None, **campos):
    campos.setdefault("personaje_id", _personaje(admin, "Goku"))
    datos = {k: str(v) for k, v in campos.items() if v is not None}
    archivos = {"foto": ("foto.png", foto, "image/png")} if foto else None
    return admin.post(f"/api/public/invitaciones/{inv['token']}/aceptar", data=datos, files=archivos)


def _png(color=(200, 80, 20), lado=300) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (lado, lado), color).save(buf, "PNG")
    return buf.getvalue()


def _jugador_en_lista(admin, jugador_id: int) -> dict:
    return next(j for j in admin.get("/api/admin/jugadores").json() if j["id"] == jugador_id)


def _rechazar(admin, inv: dict, **cuerpo):
    return admin.post(f"/api/public/invitaciones/{inv['token']}/rechazar", json=cuerpo)


def _fila(admin, t: dict, inv: dict) -> dict:
    lista = admin.get(f"/api/admin/torneos/{t['id']}/invitaciones").json()["invitaciones"]
    return next(i for i in lista if i["id"] == inv["id"])


def _inscritos(admin, t: dict) -> list[dict]:
    return admin.get(f"/api/admin/torneos/{t['id']}").json()["inscripciones"]


def _archivo(inv: dict) -> Path:
    return ajustes().media / inv["imagen"].removeprefix("/media/")


def _personaje(admin, nombre: str) -> int:
    return next(p["id"] for p in admin.get("/api/admin/personajes").json() if p["nombre"] == nombre)


def test_imagen_con_textos_extremos(tmp_path):
    peso = generar(
        DatosInvitacion(
            marca="BT3",
            titulo="Copa " + "Kaio Sama " * 20,
            organizador="Ñandú 🐉 " + "X" * 80,
            destinatario="Y" * 90,
            fecha=datetime(2027, 1, 16, 23, tzinfo=UTC),
            lugar="L" * 200,
            zona="Zona/Invalida",
        ),
        tmp_path / "x.jpg",
    )
    assert peso <= PESO_MAXIMO
    with Image.open(tmp_path / "x.jpg") as im:
        assert im.size == (ANCHO, ALTO) and im.format == "JPEG"


def test_crear_es_para_alguien_y_genera_imagen(admin):
    t = _torneo(admin, lugar="Online", fecha_inicio="2027-01-16T23:00:00Z")
    url = f"/api/admin/torneos/{t['id']}/invitaciones"
    assert admin.post(url, json={"organizador": "Alejo"}).status_code == 422  # falta el destinatario
    assert admin.post(url, json={"destinatario": " ", "organizador": "Alejo"}).status_code in (409, 422)

    inv = _invitar(admin, t, "Recien Llegado", dias_validez=7)
    assert (
        inv["estado"] == "pendiente" and inv["destinatario"] == "Recien Llegado" and inv["jugador_id"] is None
    )
    assert len(inv["token"]) >= 10 and inv["expira"] and inv["visitas"] == 0
    with Image.open(_archivo(inv)) as im:
        assert im.size == (1200, 630) and im.format == "JPEG"
    assert _archivo(inv).stat().st_size <= PESO_MAXIMO
    assert admin.get(inv["imagen"]).headers["content-type"] == "image/jpeg"
    assert admin.get(url).json()["organizador_sugerido"] == "Alejo"


def test_una_sola_invitacion_vigente_por_persona(admin):
    t = _torneo(admin)
    _invitar(admin, t, "Nimbus")
    url = f"/api/admin/torneos/{t['id']}/invitaciones"
    for nombre in ("Nimbus", "  nimbus  "):
        r = admin.post(url, json={"destinatario": nombre, "organizador": "Alejo"})
        assert r.status_code == 409 and "pendiente" in r.json()["detail"]

    # Si es del catálogo, queda vinculada y no se puede invitar dos veces ni a alguien ya inscrito.
    zenkai = _jugador(admin, "Zenkai Unico")
    inv = _invitar(admin, t, "zenkai unico")
    assert inv["jugador_id"] == zenkai["id"] and inv["destinatario"] == "Zenkai Unico"
    r = admin.post(
        url, json={"destinatario": "Otro nombre", "jugador_id": zenkai["id"], "organizador": "Alejo"}
    )
    assert r.status_code == 409

    inscrito = _jugador(admin, "Ya Inscrito")
    assert (
        admin.post(
            f"/api/admin/torneos/{t['id']}/inscripciones", json={"jugador_id": inscrito["id"]}
        ).status_code
        == 201
    )
    r = admin.post(url, json={"destinatario": "Ya Inscrito", "organizador": "Alejo"})
    assert r.status_code == 409 and "ya está inscrito" in r.json()["detail"]


def test_invitacion_exige_personaje(admin):
    t = _torneo(admin)
    inv = _invitar(admin, t, "Sin personaje")
    r = _aceptar(admin, inv, apodo="Sin personaje", personaje_id=None)
    assert r.status_code == 422
    assert _ver(admin, inv)["respuesta"] == "pendiente"
    assert _inscritos(admin, t) == []


def test_confirmar_una_persona_nueva(admin):
    t = _torneo(admin, titulo="Copa Secreta")  # borrador
    inv = _invitar(admin, t, "Otro Recien Llegado")
    goku = _personaje(admin, "Goku")

    d = _ver(admin, inv)
    assert d["respuesta"] == "pendiente" and d["apodo_fijo"] is None and d["cierre"] is None
    assert (
        d["destinatario"] == "Otro Recien Llegado"
        and d["torneo"]["publico"] is False
        and len(d["personajes"]) >= 16
    )
    assert "inscripciones" not in d["torneo"]

    r = _aceptar(admin, inv, apodo="Kaio", personaje_id=goku)
    assert r.status_code == 200, r.text
    d = r.json()
    assert (
        d["respuesta"] == "aceptada"
        and d["inscripcion"]["apodo"] == "Kaio"
        and d["inscripcion"]["personaje"]["nombre"] == "Goku"
    )
    assert d["personajes"] == []

    insc = _inscritos(admin, t)
    assert [i["jugador"]["apodo"] for i in insc] == ["Kaio"] and insc[0]["personaje"]["nombre"] == "Goku"
    assert any(j["apodo"] == "Kaio" for j in admin.get("/api/admin/jugadores").json())

    # Un solo uso: ni confirmar de nuevo, ni rechazar. El enlace sigue mostrando el resultado.
    assert _aceptar(admin, inv, apodo="Otro").status_code == 409
    assert _rechazar(admin, inv).status_code == 409
    assert _ver(admin, inv)["respuesta"] == "aceptada"
    assert len(_inscritos(admin, t)) == 1
    fila = _fila(admin, t, inv)
    assert (
        fila["estado"] == "aceptada"
        and fila["apodo"] == "Kaio"
        and fila["personaje"] == "Goku"
        and fila["respondida"]
    )


def test_confirmar_un_jugador_del_catalogo_no_lo_duplica(admin):
    t = _torneo(admin)
    existente = _jugador(admin, "Nimbus Catalogo")
    inv = _invitar(admin, t, "Nimbus Catalogo")
    assert _ver(admin, inv)["apodo_fijo"] == "Nimbus Catalogo"

    r = _aceptar(admin, inv, apodo="Intento de cambiar el apodo", personaje_id=_personaje(admin, "Vegeta"))
    assert r.status_code == 200, r.text
    assert r.json()["inscripcion"]["apodo"] == "Nimbus Catalogo"
    insc = _inscritos(admin, t)
    assert [i["jugador"]["id"] for i in insc] == [existente["id"]] and insc[0]["personaje"][
        "nombre"
    ] == "Vegeta"
    apodos = [j["apodo"] for j in admin.get("/api/admin/jugadores").json()]
    assert apodos.count("Nimbus Catalogo") == 1 and "Intento de cambiar el apodo" not in apodos


def test_apodo_ajeno_o_personaje_invalido_no_consumen_la_invitacion(admin):
    t = _torneo(admin)
    _jugador(admin, "Apodo Ocupado")
    inv = _invitar(admin, t, "Persona Nueva")

    r = _aceptar(admin, inv, apodo="apodo ocupado")
    assert r.status_code == 409 and "apodo" in r.json()["detail"].lower()
    assert _aceptar(admin, inv, personaje_id=987654).status_code == 422
    assert _ver(admin, inv)["respuesta"] == "pendiente" and _inscritos(admin, t) == []
    assert not any(j["apodo"] == "apodo ocupado" for j in admin.get("/api/admin/jugadores").json())

    assert _aceptar(admin, inv, apodo="Apodo Libre").status_code == 200
    assert [i["jugador"]["apodo"] for i in _inscritos(admin, t)] == ["Apodo Libre"]


def test_rechazar_dejar_motivo_y_reabrir(admin):
    t = _torneo(admin)
    inv = _invitar(admin, t, "Dende")
    r = _rechazar(admin, inv, motivo="No puedo ese día\x00\n")
    assert r.status_code == 200 and r.json()["respuesta"] == "rechazada"
    fila = _fila(admin, t, inv)
    assert fila["estado"] == "rechazada" and fila["motivo"] == "No puedo ese día"
    assert _aceptar(admin, inv).status_code == 409 and _rechazar(admin, inv).status_code == 409
    assert _inscritos(admin, t) == []

    assert admin.post(f"/api/admin/invitaciones/{inv['id']}/reabrir").json()["estado"] == "pendiente"
    assert admin.post(f"/api/admin/invitaciones/{inv['id']}/reabrir").status_code == 409  # ya está pendiente
    assert _fila(admin, t, inv)["motivo"] is None
    assert _aceptar(admin, inv, apodo="Dende Volvio").status_code == 200


def test_sin_cupos_o_con_la_etapa_generada_no_se_puede_confirmar(admin):
    a, b = _jugador(admin, "Cupo A"), _jugador(admin, "Cupo B")
    lleno = _torneo(admin, titulo="Lleno", cupos=2, jugadores=[a["id"], b["id"]])
    inv = _invitar(admin, lleno, "Cupo C")
    d = _ver(admin, inv)
    assert d["cierre"] == "Se completaron los cupos." and d["personajes"] == []
    r = _aceptar(admin, inv, apodo="Cupo C")
    assert r.status_code == 409 and "cupos" in r.json()["detail"]
    assert _ver(admin, inv)["respuesta"] == "pendiente" and len(_inscritos(admin, lleno)) == 2
    assert not any(j["apodo"] == "Cupo C" for j in admin.get("/api/admin/jugadores").json())
    assert _rechazar(admin, inv, motivo="Sin lugar").status_code == 200  # rechazar siempre se puede

    c, d2 = _jugador(admin, "Gen A"), _jugador(admin, "Gen B")
    cerrado = _torneo(admin, titulo="Cerrado", cupos=8, jugadores=[c["id"], d2["id"]])
    inv2 = _invitar(admin, cerrado, "Gen Tarde")
    etapa = cerrado["etapas"][0]["id"]
    assert admin.post(f"/api/admin/etapas/{etapa}/generar", json={}).status_code == 200
    assert "cerraron" in _ver(admin, inv2)["cierre"]
    assert _aceptar(admin, inv2, apodo="Gen Tarde").status_code == 409
    assert _ver(admin, inv2)["respuesta"] == "pendiente"


def test_vigencia_revocar_y_reactivar(admin):
    t = _torneo(admin)
    inv = _invitar(admin, t, "Roshi")
    primera = _archivo(inv)

    ayer = (datetime.now(UTC) - timedelta(days=1)).isoformat()
    r = admin.patch(f"/api/admin/invitaciones/{inv['id']}", json={"expira": ayer})
    assert r.json()["estado"] == "vencida"
    assert admin.get(f"/api/public/invitaciones/{inv['token']}").status_code == 410
    assert _aceptar(admin, inv, apodo="Roshi").status_code == 410
    assert (
        admin.patch(f"/api/admin/invitaciones/{inv['id']}", json={"expira": None}).json()["estado"]
        == "pendiente"
    )

    r = admin.patch(f"/api/admin/invitaciones/{inv['id']}", json={"activa": False})
    assert (
        r.json()["estado"] == "revocada"
        and r.json()["imagen"] is None
        and not _archivo(inv).exists()
        or not primera.exists()
    )
    assert admin.get(f"/api/public/invitaciones/{inv['token']}").status_code == 410
    assert _rechazar(admin, inv).status_code == 410
    assert admin.post(f"/api/admin/invitaciones/{inv['id']}/regenerar").status_code == 409
    r = admin.patch(f"/api/admin/invitaciones/{inv['id']}", json={"activa": True})
    assert r.json()["estado"] == "pendiente" and _archivo(r.json()).exists()

    # Una vez respondida, ya no se revoca ni se cambia el vencimiento.
    assert _aceptar(admin, inv, apodo="Roshi Ok").status_code == 200
    assert admin.patch(f"/api/admin/invitaciones/{inv['id']}", json={"activa": False}).status_code == 409
    assert admin.patch(f"/api/admin/invitaciones/{inv['id']}", json={"expira": ayer}).status_code == 409
    assert _ver(admin, inv)["respuesta"] == "aceptada"


def test_cambiar_destinatario_y_organizador(admin):
    t = _torneo(admin)
    inv = _invitar(admin, t, "Nombre Mal")
    r = admin.patch(
        f"/api/admin/invitaciones/{inv['id']}", json={"destinatario": "Nombre Bien", "organizador": "Kame"}
    )
    assert (
        r.status_code == 200
        and r.json()["destinatario"] == "Nombre Bien"
        and r.json()["organizador"] == "Kame"
    )
    assert r.json()["imagen"] != inv["imagen"] and not _archivo(inv).exists() and _archivo(r.json()).exists()

    otra = _invitar(admin, t, "Otra Persona")
    assert (
        admin.patch(f"/api/admin/invitaciones/{otra['id']}", json={"destinatario": "nombre bien"}).status_code
        == 409
    )

    vinculada = _invitar(admin, t, _jugador(admin, "Del Catalogo")["apodo"])
    assert (
        admin.patch(f"/api/admin/invitaciones/{vinculada['id']}", json={"destinatario": "Otro"}).status_code
        == 409
    )

    assert _aceptar(admin, inv, apodo="Nombre Bien").status_code == 200
    assert (
        admin.patch(f"/api/admin/invitaciones/{inv['id']}", json={"destinatario": "Nadie"}).status_code == 409
    )
    assert (
        admin.post(f"/api/admin/invitaciones/{inv['id']}/regenerar").status_code == 200
    )  # la imagen sí se puede rehacer


def test_quitar_al_inscrito_permite_reabrir_sin_duplicar_jugador(admin):
    t = _torneo(admin)
    inv = _invitar(admin, t, "Yamcha Quitado")
    assert _aceptar(admin, inv, apodo="Yamcha Q").status_code == 200
    insc = _inscritos(admin, t)[0]
    assert admin.post(f"/api/admin/invitaciones/{inv['id']}/reabrir").status_code == 409  # sigue inscrito

    assert admin.delete(f"/api/admin/inscripciones/{insc['id']}").status_code == 200
    fila = _fila(admin, t, inv)
    assert fila["estado"] == "aceptada" and fila["quitado"] is True and fila["inscripcion_id"] is None
    assert (
        admin.post(
            f"/api/admin/torneos/{t['id']}/invitaciones",
            json={"destinatario": "Yamcha Q", "organizador": "A"},
        ).status_code
        == 409
    )

    assert admin.post(f"/api/admin/invitaciones/{inv['id']}/reabrir").json()["estado"] == "pendiente"
    d = _ver(admin, inv)
    assert d["apodo_fijo"] == "Yamcha Q"  # ya existe en el catálogo: se reutiliza, no se duplica
    assert _aceptar(admin, inv, apodo="Intento Nuevo").status_code == 200
    assert [i["jugador"]["apodo"] for i in _inscritos(admin, t)] == ["Yamcha Q"]
    assert sum(j["apodo"] == "Yamcha Q" for j in admin.get("/api/admin/jugadores").json()) == 1


def test_confirmaciones_simultaneas_inscriben_una_sola_vez(app, admin):
    t = _torneo(admin, titulo="Carrera")
    inv = _invitar(admin, t, "Doble Clic")
    personaje = _personaje(admin, "Goku")

    def intento(n: int) -> int:
        # Sin «with»: no vuelve a ejecutar el arranque de la aplicación (migraciones) en cada hilo.
        c = TestClient(app, base_url="http://publico.local")
        return c.post(
            f"/api/public/invitaciones/{inv['token']}/aceptar",
            data={"apodo": "Doble Clic", "personaje_id": str(personaje)},
        ).status_code

    with ThreadPoolExecutor(max_workers=8) as pool:
        codigos = list(pool.map(intento, range(8)))
    assert codigos.count(200) == 1, codigos
    assert all(c == 409 for c in codigos if c != 200), codigos
    assert [i["jugador"]["apodo"] for i in _inscritos(admin, t)] == ["Doble Clic"]
    assert sum(j["apodo"] == "Doble Clic" for j in admin.get("/api/admin/jugadores").json()) == 1


def test_lote(admin):
    t = _torneo(admin)
    url = f"/api/admin/torneos/{t['id']}/invitaciones/lote"
    cuerpo = {"destinatarios": ["Ana", "Beto", "ana", "  ", "3. Carla", "- Dani"], "organizador": "Alejo"}
    r = admin.post(url, json=cuerpo)
    assert r.status_code == 201, r.text
    assert [i["destinatario"] for i in r.json()["creadas"]] == ["Ana", "Beto", "Carla", "Dani"]
    assert len(r.json()["omitidas"]) == 1 and "repetido" in r.json()["omitidas"][0]
    assert all(_archivo(i).exists() for i in r.json()["creadas"])

    r = admin.post(url, json={"destinatarios": ["Ana", "Eva"], "organizador": "Alejo"})
    assert [i["destinatario"] for i in r.json()["creadas"]] == ["Eva"]
    assert "pendiente" in r.json()["omitidas"][0]
    assert len(admin.get(f"/api/admin/torneos/{t['id']}/invitaciones").json()["invitaciones"]) == 5


def test_visitas_solo_de_personas(admin):
    t = _torneo(admin)
    inv = _invitar(admin, t, "Visitante")
    _ver(admin, inv, **WHATSAPP)
    admin.get(f"/api/public/invitaciones/{inv['token']}", headers={"user-agent": ""})
    assert _fila(admin, t, inv)["visitas"] == 0
    _ver(admin, inv, **NAVEGADOR)
    _ver(admin, inv, **NAVEGADOR)
    fila = _fila(admin, t, inv)
    assert fila["visitas"] == 2 and fila["ultima_visita"]
    assert admin.get(f"/api/public/torneos/{t['slug']}").status_code == 404  # el borrador sigue privado


def test_borrar_invitacion_y_torneo_limpian_archivos(admin):
    t = _torneo(admin)
    a, b = _invitar(admin, t, "A Borrar"), _invitar(admin, t, "B Borrar")
    assert admin.delete(f"/api/admin/invitaciones/{a['id']}").status_code == 204
    assert not _archivo(a).exists() and _archivo(b).exists()
    assert admin.get(f"/api/public/invitaciones/{a['token']}").status_code == 404

    assert admin.delete(f"/api/admin/torneos/{t['id']}").status_code == 204
    assert not _archivo(b).exists()
    assert admin.get(f"/api/public/invitaciones/{b['token']}").status_code == 404


def test_portada_del_torneo_como_fondo(admin):
    t = _torneo(admin, titulo="Con portada")
    buf = io.BytesIO()
    Image.new("RGB", (1600, 900), (20, 120, 220)).save(buf, "PNG")
    r = admin.post(
        f"/api/admin/torneos/{t['id']}/portada", files={"archivo": ("p.png", buf.getvalue(), "image/png")}
    )
    assert r.status_code == 200, r.text
    inv = _invitar(admin, t, "Con Fondo")
    with Image.open(_archivo(inv)) as im:
        azul = im.convert("RGB").getpixel((1100, 300))
    assert azul[2] > azul[0] + 40, "el fondo del torneo se ve a la derecha, donde el velo es más suave"


def test_exige_sesion_para_administrar(cliente):
    assert cliente.get("/api/admin/torneos/1/invitaciones").status_code == 401
    cuerpo = {"destinatario": "x", "organizador": "y"}
    assert cliente.post("/api/admin/torneos/1/invitaciones", json=cuerpo).status_code in (401, 403)
    assert cliente.post("/api/admin/invitaciones/1/reabrir").status_code in (401, 403)


def test_frena_a_quien_prueba_codigos(cliente):
    limite_invitaciones.limpiar()
    try:
        codigos = [cliente.get(f"/api/public/invitaciones/codigo-{n}").status_code for n in range(20)]
        assert codigos[:15] == [404] * 15 and 429 in codigos[15:]
        r = cliente.post("/api/public/invitaciones/otro/aceptar", json={})
        assert r.status_code == 429 and "Retry-After" in r.headers
    finally:
        limite_invitaciones.limpiar()


def test_ubicacion_solo_en_la_invitacion(admin):
    t = _torneo(admin, titulo="Copa Mapa")
    ruta = f"/api/admin/torneos/{t['id']}"
    assert admin.patch(ruta, json={"latitud": -34.6}).status_code >= 400
    assert admin.patch(ruta, json={"latitud": 91, "longitud": 0}).status_code == 422
    assert admin.patch(ruta, json={"latitud": -34.6, "longitud": -58.4}).status_code == 200
    ver = _ver(admin, _invitar(admin, t, "Mapache"))
    assert (ver["torneo"]["latitud"], ver["torneo"]["longitud"]) == (-34.6, -58.4)
    admin.post(f"{ruta}/estado", json={"estado": "inscripciones"})
    publico = admin.get(f"/api/public/torneos/{t['slug']}").json()["torneo"]
    assert "latitud" not in publico
    assert admin.patch(ruta, json={"latitud": None, "longitud": None}).json()["latitud"] is None


def test_confirmar_con_foto_y_bio(admin):
    t = _torneo(admin, titulo="Copa Perfil Nuevo")
    inv = _invitar(admin, t, "Perfilín Original")
    r = _aceptar(admin, inv, apodo="Perfilín Pro", bio="  Me gusta el ki  ", foto=_png())
    assert r.status_code == 200, r.text
    j = next(x for x in admin.get("/api/admin/jugadores").json() if x["apodo"] == "Perfilín Pro")
    assert j["bio"] == "Me gusta el ki"
    assert j["foto"]["url"].startswith("/media/")


def test_confirmar_sin_foto_ni_bio_sigue_funcionando(admin):
    t = _torneo(admin, titulo="Copa Sin Perfil")
    inv = _invitar(admin, t, "Sin Perfil")
    assert _aceptar(admin, inv, apodo="Sin Perfil Ok").status_code == 200
    j = next(x for x in admin.get("/api/admin/jugadores").json() if x["apodo"] == "Sin Perfil Ok")
    assert j["bio"] is None and j["foto"] is None


def test_perfil_del_catalogo_no_se_pisa(admin):
    t = _torneo(admin, titulo="Copa Catalogo Perfil")
    j = _jugador(admin, "Catalogado Perfil")
    assert admin.patch(f"/api/admin/jugadores/{j['id']}", json={"bio": "Bio original"}).status_code == 200
    inv = _invitar(admin, t, "Catalogado Perfil", jugador_id=j["id"])
    assert _aceptar(admin, inv, bio="Bio nueva", foto=_png()).status_code == 200
    despues = _jugador_en_lista(admin, j["id"])
    assert despues["bio"] == "Bio original"
    assert despues["foto"] is not None


def test_foto_invalida_no_confirma(admin):
    t = _torneo(admin, titulo="Copa Foto Mala")
    inv = _invitar(admin, t, "Rebelde Foto")
    r = _aceptar(admin, inv, apodo="Rebelde Foto", foto=b"no soy una imagen")
    assert r.status_code == 422
    assert _ver(admin, inv)["respuesta"] == "pendiente"
