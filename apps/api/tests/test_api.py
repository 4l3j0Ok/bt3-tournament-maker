import io
import json

from PIL import Image

from app.config import ajustes

from .conftest import CLAVE, USUARIO


def test_salud_y_sin_torneo_actual(cliente):
    assert cliente.get("/api/salud").json() == {"estado": "ok"}
    r = cliente.get("/api/public/actual")
    assert r.status_code == 404 and r.json()["detail"] == "sin_torneo"


def test_login_incorrecto_y_bloqueo(cliente):
    for _ in range(5):
        r = cliente.post("/api/admin/auth/login", json={"usuario": USUARIO, "clave": "mala"})
        assert r.status_code == 401
    r = cliente.post("/api/admin/auth/login", json={"usuario": USUARIO, "clave": CLAVE})
    assert r.status_code == 429 and "Retry-After" in r.headers


def test_rutas_admin_exigen_sesion_y_csrf(cliente):
    assert cliente.get("/api/admin/torneos").status_code == 401
    r = cliente.post("/api/admin/auth/login", json={"usuario": USUARIO, "clave": CLAVE})
    assert r.status_code == 200
    assert (
        "httponly" in r.headers["set-cookie"].lower() and "samesite=strict" in r.headers["set-cookie"].lower()
    )
    assert cliente.get("/api/admin/torneos").status_code == 200
    r = cliente.post("/api/admin/jugadores", json={"apodo": "Sin token"})
    assert r.status_code == 403
    r = cliente.post(
        "/api/admin/jugadores",
        json={"apodo": "Otro origen"},
        headers={"X-CSRF-Token": r.request.headers.get("x-csrf-token", ""), "Origin": "https://malo.example"},
    )
    assert r.status_code == 403


def test_host_de_admin(app, cliente, monkeypatch):
    monkeypatch.setenv("BT3_HOSTS_ADMIN", "panel.netbird")
    ajustes.cache_clear()
    try:
        assert cliente.get("/api/admin/auth/yo").status_code == 404
        r = cliente.get("/api/admin/auth/yo", headers={"X-Forwarded-Host": "panel.netbird"})
        assert r.status_code == 401
        assert cliente.get("/api/public/torneos").status_code == 200
    finally:
        monkeypatch.delenv("BT3_HOSTS_ADMIN")
        ajustes.cache_clear()


def _png(ancho=400, alto=300, color=(200, 80, 20)) -> bytes:
    salida = io.BytesIO()
    Image.new("RGB", (ancho, alto), color).save(salida, "PNG")
    return salida.getvalue()


def test_torneo_completo(admin):
    r = admin.get("/api/admin/personajes")
    assert len(r.json()) == 16 and all(p["imagen"] for p in r.json())

    r = admin.post(
        "/api/admin/torneos", json={"titulo": "Copa Kaio", "plantilla": "grupos_llaves", "cupos": 8}
    )
    assert r.status_code == 201, r.text
    t = r.json()
    tid = t["id"]
    assert [e["tipo"] for e in t["etapas"]] == ["grupos", "eliminacion"]

    lote = "\n".join(
        f"{n}, {p}"
        for n, p in [
            ("Zenkai", "Goku"),
            ("Kaioken", "Vegeta"),
            ("Nimbus", "Gohan"),
            ("Senzu", "trunks"),
            ("Namek", "Frieza"),
            ("Capsula", "Cell"),
            ("Dende", "Krillin"),
            ("Roshi", "Gotenks"),
        ]
    )
    r = admin.post(f"/api/admin/torneos/{tid}/inscripciones/lote", json={"texto": lote})
    assert r.status_code == 200 and len(r.json()["inscritos"]) == 8, r.text
    r = admin.post(f"/api/admin/torneos/{tid}/inscripciones", json={"nuevo": {"apodo": "Sobra"}})
    assert r.status_code == 409  # cupos llenos

    t = admin.get(f"/api/admin/torneos/{tid}").json()
    assert all(i["personaje"] for i in t["inscripciones"])
    grupos, llaves = t["etapas"]
    r = admin.patch(f"/api/admin/etapas/{grupos['id']}", json={"config": {"grupos": 2, "avanzan": 2}})
    assert r.status_code == 200

    assert admin.post(f"/api/admin/torneos/{tid}/actual").status_code == 409  # borrador
    assert admin.post(f"/api/admin/torneos/{tid}/estado", json={"estado": "en_curso"}).status_code == 409

    r = admin.post(f"/api/admin/etapas/{grupos['id']}/generar", json={"semilla": 3})
    assert r.status_code == 200 and r.json()["partidos"] == 12, r.text
    assert admin.post(f"/api/admin/etapas/{llaves['id']}/generar", json={}).status_code == 200

    assert admin.post(f"/api/admin/torneos/{tid}/estado", json={"estado": "en_curso"}).status_code == 200
    assert admin.post(f"/api/admin/torneos/{tid}/actual").status_code == 200

    def jugar_listos() -> int:
        calc = admin.get(f"/api/admin/torneos/{tid}").json()["calculo"]
        listos = [p for p in calc["partidos"] if p["estado"] == "listo"]
        for p in listos:
            gana_a = (p["a"]["jugador"] or 0) < (p["b"]["jugador"] or 0)
            n = (p["mejor_de"] + 1) // 2
            r = admin.put(
                f"/api/admin/partidos/{p['id']}/resultado",
                json={"puntos_a": n if gana_a else 1, "puntos_b": 1 if gana_a else n},
            )
            assert r.status_code == 200, r.text
        return len(listos)

    calc = admin.get(f"/api/admin/torneos/{tid}").json()["calculo"]
    p0 = next(p for p in calc["partidos"] if p["estado"] == "listo")
    r = admin.put(f"/api/admin/partidos/{p0['id']}/resultado", json={"puntos_a": 3, "puntos_b": 0})
    assert r.status_code == 422  # al mejor de 3 el ganador suma 2
    r = admin.put(f"/api/admin/partidos/{p0['id']}/resultado", json={"wo": "b"})
    assert r.status_code == 200
    ultimo = admin.get(f"/api/admin/torneos/{tid}/auditoria").json()[0]
    assert ultimo["accion"] == "resultado" and ultimo["deshacible"]
    assert admin.post(f"/api/admin/auditoria/{ultimo['id']}/deshacer").status_code == 200
    calc = admin.get(f"/api/admin/torneos/{tid}").json()["calculo"]
    assert next(p for p in calc["partidos"] if p["id"] == p0["id"])["estado"] == "listo"

    while jugar_listos():
        pass
    publico = admin.get("/api/public/actual").json()
    assert publico["campeon"] is not None and publico["fase_texto"] == "Torneo finalizado"
    assert publico["torneo"]["titulo"] == "Copa Kaio"
    nombre_campeon = next(x["nombre"] for x in publico["participantes"] if x["id"] == publico["campeon"])

    v1 = admin.get("/api/public/actual/version").json()["version"]
    r = admin.patch(
        f"/api/admin/torneos/{tid}",
        json={
            "titulo": "Copa Kaio 2026",
            "textos": {"anuncio": "¡Final!"},
            "secciones": {"formato": False},
            "reglas": ["Uno", " ", "Dos"],
        },
    )
    assert r.status_code == 200
    v2 = admin.get("/api/public/actual/version").json()["version"]
    assert v1 != v2
    publico = admin.get("/api/public/actual").json()
    assert publico["torneo"]["textos"]["anuncio"] == "¡Final!" and publico["torneo"]["reglas"] == [
        "Uno",
        "Dos",
    ]
    assert publico["torneo"]["secciones"]["formato"] is False

    msg = admin.get(f"/api/admin/torneos/{tid}/mensaje", params={"tipo": "resultados"}).json()["texto"]
    assert "Últimos resultados" in msg and nombre_campeon in msg
    ics = admin.get(f"/api/public/torneos/{publico['torneo']['slug']}/calendario.ics")
    assert ics.status_code == 200 and ics.text.startswith("BEGIN:VCALENDAR") and "BEGIN:VEVENT" in ics.text

    salon = admin.get("/api/public/salon").json()
    assert salon["campeones"][0]["campeon"]["nombre"] == nombre_campeon
    slug = salon["ranking"][0]["jugador"]["slug"]
    perfil = admin.get(f"/api/public/jugadores/{slug}").json()
    assert perfil["titulos"] == 1 and perfil["cara_a_cara"]

    # Foto con recorte: se guarda cuadrada y recodificada a WebP.
    jugador_id = admin.get(f"/api/admin/torneos/{tid}").json()["inscripciones"][0]["jugador"]["id"]
    r = admin.post(
        f"/api/admin/jugadores/{jugador_id}/foto",
        files={"archivo": ("foto.png", _png(), "image/png")},
        data={"x": "50", "y": "20", "ancho": "200", "alto": "200"},
    )
    assert r.status_code == 200, r.text
    foto = r.json()["foto"]
    assert foto["ancho"] == foto["alto"] == 200 and foto["url"].endswith(".webp")
    assert admin.get(foto["url"]).headers["cache-control"].startswith("public")
    r = admin.post(
        f"/api/admin/jugadores/{jugador_id}/foto", files={"archivo": ("x.png", b"no soy imagen", "image/png")}
    )
    assert r.status_code == 422

    # Exportar e importar conserva el resultado.
    exportado = admin.get(f"/api/admin/torneos/{tid}/exportar").json()
    r = admin.post(
        "/api/admin/torneos/importar",
        files={"archivo": ("t.json", json.dumps(exportado).encode(), "application/json")},
    )
    assert r.status_code == 201, r.text
    copia = r.json()
    assert copia["estado"] == "borrador"
    assert copia["calculo"]["campeon"] is not None
    campeon_copia = next(i for i in copia["inscripciones"] if i["id"] == copia["calculo"]["campeon"])
    assert campeon_copia["jugador"]["apodo"] == nombre_campeon
    # El borrador no es público salvo con token de vista previa.
    assert admin.get(f"/api/public/torneos/{copia['slug']}").status_code == 404
    token = admin.post(f"/api/admin/torneos/{copia['id']}/vista-previa").json()["texto"]
    r = admin.get(f"/api/public/torneos/{copia['slug']}", params={"previa": token})
    assert r.status_code == 200 and r.json()["vista_previa"] is True

    r = admin.post("/api/admin/respaldos")
    assert r.status_code == 201
    assert admin.get(f"/api/admin/respaldos/{r.json()['nombre']}").status_code == 200
    assert admin.get("/api/admin/respaldos/..%2Fbt3.db").status_code in (404, 422)


def test_cambio_de_resultado_invalida_los_siguientes(admin):
    jugadores = [admin.post("/api/admin/jugadores", json={"apodo": f"Inv{i}"}).json()["id"] for i in range(4)]
    t = admin.post(
        "/api/admin/torneos", json={"titulo": "Invalidar", "plantilla": "eliminacion", "jugadores": jugadores}
    ).json()
    etapa = t["etapas"][0]["id"]
    admin.post(f"/api/admin/etapas/{etapa}/generar", json={})
    calc = admin.get(f"/api/admin/torneos/{t['id']}").json()["calculo"]
    w11 = next(p for p in calc["partidos"] if p["clave"] == "W1-1")
    w12 = next(p for p in calc["partidos"] if p["clave"] == "W1-2")
    admin.put(f"/api/admin/partidos/{w11['id']}/resultado", json={"puntos_a": 2, "puntos_b": 0})
    admin.put(f"/api/admin/partidos/{w12['id']}/resultado", json={"puntos_a": 2, "puntos_b": 0})
    calc = admin.get(f"/api/admin/torneos/{t['id']}").json()["calculo"]
    final = next(p for p in calc["partidos"] if p["clave"] == "W2-1")
    assert (
        admin.put(
            f"/api/admin/partidos/{final['id']}/resultado", json={"puntos_a": 3, "puntos_b": 1}
        ).status_code
        == 200
    )
    r = admin.put(f"/api/admin/partidos/{w11['id']}/resultado", json={"puntos_a": 0, "puntos_b": 2})
    assert r.json()["invalidados"] == [final["id"]]


def test_doble_y_suizo_desde_la_api(admin):
    ids = [admin.post("/api/admin/jugadores", json={"apodo": f"Sz{i}"}).json()["id"] for i in range(6)]
    t = admin.post(
        "/api/admin/torneos", json={"titulo": "Suiza", "plantilla": "suizo_llaves", "jugadores": ids}
    ).json()
    suizo, llaves = t["etapas"]
    admin.patch(f"/api/admin/etapas/{suizo['id']}", json={"config": {"avanzan": 4, "rondas": 3}})
    r = admin.post(f"/api/admin/etapas/{suizo['id']}/generar", json={})
    assert r.status_code == 200, r.text
    for ronda in range(3):
        calc = admin.get(f"/api/admin/torneos/{t['id']}").json()["calculo"]
        for p in [p for p in calc["partidos"] if p["estado"] == "listo"]:
            admin.put(f"/api/admin/partidos/{p['id']}/resultado", json={"puntos_a": 2, "puntos_b": 1})
        if ronda < 2:
            assert admin.post(f"/api/admin/etapas/{suizo['id']}/ronda").status_code == 200
    assert admin.post(f"/api/admin/etapas/{suizo['id']}/ronda").status_code == 409
    calc = admin.get(f"/api/admin/torneos/{t['id']}").json()["calculo"]
    assert calc["etapas"][0]["estado"] == "completa"
    assert admin.post(f"/api/admin/etapas/{llaves['id']}/generar", json={}).status_code == 200
    calc = admin.get(f"/api/admin/torneos/{t['id']}").json()["calculo"]
    assert len([p for p in calc["partidos"] if p["estado"] == "listo"]) == 2


def test_enlaces_del_sitio(admin):
    assert admin.put("/api/admin/sitio", json={"descarga_url": "javascript:alert(1)"}).status_code == 422
    r = admin.put(
        "/api/admin/sitio",
        json={"descarga_url": "https://ejemplo.test/bt3.zip", "discord_url": "https://discord.gg/abc"},
    )
    assert r.status_code == 200, r.text
    assert admin.get("/api/public/sitio").json()["discord_url"] == "https://discord.gg/abc"
    assert (
        admin.put("/api/admin/sitio", json={"descarga_url": "", "discord_url": ""}).json()["descarga_url"]
        == ""
    )
