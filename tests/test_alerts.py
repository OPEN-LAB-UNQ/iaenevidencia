"""
Tests del sistema de alertas (/alertas). Aislan DATABASE_PATH/VERIFICADOR_LOG
en un directorio temporal para no leer ni escribir el data/alerts.json real:
el sitio es publico y create_app() por defecto apunta a los paths de .env.
"""
from __future__ import annotations

import json

import pytest

from tests.auth_helpers import authenticate_test_client
from verificador.web import create_app

REVIEW_KEY = "clave-revisor-test"


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "verificador.sqlite3"))
    monkeypatch.setenv("VERIFICADOR_LOG", str(tmp_path / "audit.jsonl"))
    app = create_app()
    app.config["TESTING"] = True
    client = app.test_client()
    authenticate_test_client(app, client)
    (tmp_path / "human_review.key").write_text(REVIEW_KEY, encoding="utf-8")
    return client


def _alerts_data(tmp_path):
    path = tmp_path / "alerts.json"
    if not path.exists():
        return []
    return json.loads(path.read_text(encoding="utf-8"))


def test_alertas_page_loads_empty(client):
    resp = client.get("/alertas")
    assert resp.status_code == 200
    assert "No hay alertas todavía" in resp.get_data(as_text=True)


def test_crear_alerta_redirects_and_persists(client, tmp_path):
    resp = client.post(
        "/alertas",
        data={
            "revision_key": REVIEW_KEY,
            "tema": "Tema de prueba para tests",
            "frecuencia": "semanal",
            "enfoque": "",
            "fuentes": "Fuente X, Fuente Y",
        },
        follow_redirects=False,
    )
    assert resp.status_code == 302
    assert resp.headers["Location"].startswith("/alertas/")

    data = _alerts_data(tmp_path)
    assert len(data) == 1
    assert data[0]["topic"] == "Tema de prueba para tests"
    assert data[0]["frequency"] == "semanal"
    assert data[0]["active"] is True
    assert data[0]["expected_sources"] == "Fuente X, Fuente Y"


def test_crear_alerta_frecuencia_invalida_usa_default(client, tmp_path):
    client.post("/alertas", data={"revision_key": REVIEW_KEY, "tema": "Otro tema", "frecuencia": "cada_5_minutos"})
    data = _alerts_data(tmp_path)
    assert data[0]["frequency"] == "cada_48h"


def test_crear_alerta_sin_tema_no_persiste(client, tmp_path):
    resp = client.post("/alertas", data={"revision_key": REVIEW_KEY, "tema": "   ", "frecuencia": "semanal"})
    assert resp.status_code == 200
    assert _alerts_data(tmp_path) == []


def test_ver_alerta_detalle(client):
    resp = client.post(
        "/alertas",
        data={"revision_key": REVIEW_KEY, "tema": "Tema con detalle", "frecuencia": "manual"},
        follow_redirects=False,
    )
    alert_id = resp.headers["Location"].rsplit("/", 1)[-1]
    detail = client.get(f"/alertas/{alert_id}")
    assert detail.status_code == 200
    assert "Tema con detalle" in detail.get_data(as_text=True)


def test_ver_alerta_inexistente_404(client):
    resp = client.get("/alertas/no-existe-este-id")
    assert resp.status_code == 404


def test_crear_dos_alertas_no_se_pisan(client, tmp_path):
    client.post("/alertas", data={"revision_key": REVIEW_KEY, "tema": "Primer tema", "frecuencia": "diaria"})
    client.post("/alertas", data={"revision_key": REVIEW_KEY, "tema": "Segundo tema", "frecuencia": "mensual"})
    data = _alerts_data(tmp_path)
    assert len(data) == 2
    topics = {a["topic"] for a in data}
    assert topics == {"Primer tema", "Segundo tema"}
    ids = {a["id"] for a in data}
    assert len(ids) == 2


def test_crear_alerta_sin_clave_revisor_rechaza(client, tmp_path):
    resp = client.post("/alertas", data={"tema": "Tema sin clave", "frecuencia": "diaria"})
    assert resp.status_code == 403
    assert _alerts_data(tmp_path) == []


def test_crear_alerta_clave_revisor_incorrecta_rechaza(client, tmp_path):
    resp = client.post("/alertas", data={"revision_key": "otra", "tema": "Tema", "frecuencia": "diaria"})
    assert resp.status_code == 403
    assert _alerts_data(tmp_path) == []


def test_formulario_alertas_pide_clave_revisor(client):
    html = client.get("/alertas").get_data(as_text=True)
    assert 'name="revision_key"' in html
