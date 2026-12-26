def test_solicitud_exige_personaje(admin):
    torneo = admin.post(
        "/api/admin/torneos", json={"titulo": "Copa Personaje Obligatorio", "plantilla": "eliminacion"}
    ).json()
    admin.post(f"/api/admin/torneos/{torneo['id']}/estado", json={"estado": "inscripciones"})
    r = admin.post(
        f"/api/public/torneos/{torneo['slug']}/solicitudes",
        data={"apodo": "Sin personaje", "contacto": "@ejemplo", "origen": "Amigos"},
    )
    assert r.status_code == 422
    assert admin.get(f"/api/admin/torneos/{torneo['id']}/solicitudes").json() == []


def test_solicitud_pendiente_y_confirmacion(admin):
    torneo = admin.post(
        "/api/admin/torneos", json={"titulo": "Copa Solicitudes", "plantilla": "eliminacion"}
    ).json()
    admin.post(f"/api/admin/torneos/{torneo['id']}/estado", json={"estado": "inscripciones"})
    url = f"/api/public/torneos/{torneo['slug']}/solicitudes"
    personaje = admin.get(f"/api/public/torneos/{torneo['slug']}/formulario").json()["personajes"][0]["id"]
    respuesta = admin.post(
        url,
        data={
            "apodo": "Solicitante",
            "contacto": "@jugador",
            "origen": "Instagram",
            "personaje_id": personaje,
        },
    )
    assert respuesta.status_code == 201, respuesta.text
    assert admin.get(f"/api/admin/torneos/{torneo['id']}").json()["inscripciones"] == []
    solicitudes = admin.get(f"/api/admin/torneos/{torneo['id']}/solicitudes").json()
    assert solicitudes[0]["contacto"] == "@jugador"
    assert solicitudes[0]["origen"] == "Instagram"
    respuesta = admin.post(f"/api/admin/solicitudes/{solicitudes[0]['id']}/confirmar")
    assert respuesta.status_code == 200, respuesta.text
    assert respuesta.json()["estado"] == "confirmada"
    assert (
        admin.get(f"/api/admin/torneos/{torneo['id']}").json()["inscripciones"][0]["jugador"]["apodo"]
        == "Solicitante"
    )
    assert admin.post(f"/api/admin/solicitudes/{solicitudes[0]['id']}/confirmar").status_code == 409


def test_rechazo_y_datos_obligatorios(admin):
    torneo = admin.post(
        "/api/admin/torneos", json={"titulo": "Copa Rechazo", "plantilla": "eliminacion"}
    ).json()
    admin.post(f"/api/admin/torneos/{torneo['id']}/estado", json={"estado": "inscripciones"})
    url = f"/api/public/torneos/{torneo['slug']}/solicitudes"
    assert admin.post(url, data={"apodo": "A", "contacto": " ", "origen": "Amigos"}).status_code == 422
    personaje = admin.get(f"/api/public/torneos/{torneo['slug']}/formulario").json()["personajes"][0]["id"]
    r = admin.post(
        url, data={"apodo": "Rechazado", "contacto": "123", "origen": "Amigos", "personaje_id": personaje}
    )
    assert r.status_code == 201
    s = admin.get(f"/api/admin/torneos/{torneo['id']}/solicitudes").json()[0]
    assert admin.post(f"/api/admin/solicitudes/{s['id']}/rechazar").json()["estado"] == "rechazada"
    assert admin.post(f"/api/admin/solicitudes/{s['id']}/confirmar").status_code == 409
    assert admin.get(f"/api/admin/torneos/{torneo['id']}").json()["inscripciones"] == []


def test_solicitud_no_aprueba_sin_cupo(admin):
    torneo = admin.post(
        "/api/admin/torneos", json={"titulo": "Copa Sin Cupo", "plantilla": "eliminacion", "cupos": 2}
    ).json()
    admin.post(f"/api/admin/torneos/{torneo['id']}/estado", json={"estado": "inscripciones"})
    url = f"/api/public/torneos/{torneo['slug']}/solicitudes"
    personaje = admin.get(f"/api/public/torneos/{torneo['slug']}/formulario").json()["personajes"][0]["id"]
    assert (
        admin.post(
            url,
            data={"apodo": "Espera", "contacto": "@espera", "origen": "Amigos", "personaje_id": personaje},
        ).status_code
        == 201
    )
    s = admin.get(f"/api/admin/torneos/{torneo['id']}/solicitudes").json()[0]
    for nombre in ("Llena Uno", "Llena Dos"):
        jugador = admin.post("/api/admin/jugadores", json={"apodo": nombre}).json()
        assert (
            admin.post(
                f"/api/admin/torneos/{torneo['id']}/inscripciones", json={"jugador_id": jugador["id"]}
            ).status_code
            == 201
        )
    assert admin.post(f"/api/admin/solicitudes/{s['id']}/confirmar").status_code == 409
    assert admin.get(f"/api/admin/torneos/{torneo['id']}/solicitudes").json()[0]["estado"] == "pendiente"
