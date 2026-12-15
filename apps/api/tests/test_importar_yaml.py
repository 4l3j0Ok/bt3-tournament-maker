import json
from pathlib import Path

from app.db import nueva_sesion
from app.servicios.estado import estado_publico
from app.servicios.sembrar import SEMILLAS, importar_yaml

ORO = json.loads((Path(__file__).parent / "datos" / "oro.json").read_text())


def test_yaml_antiguo_a_la_base(app):
    with nueva_sesion() as db:
        t = importar_yaml(db, SEMILLAS / "ejemplo.yaml", actual=False)
        db.commit()
        e = estado_publico(db, t.id)
    slug = {p.id: p.slug for p in e.participantes}
    grupos, llaves = e.etapas
    assert [[slug[f.jugador] for f in g.filas] for g in grupos.grupos] == [
        [f["id"] for f in g["filas"]] for g in ORO["grupos"]
    ]
    assert [slug.get(j) for j in llaves.entrantes] == ORO["semillas"]
    assert e.jugados == ORO["jugados"] and e.total == ORO["totalPartidos"]
    assert all(p.personaje and p.personaje.imagen for p in e.participantes)
    assert e.torneo.reglas and e.torneo.inscripcion_url
