"""Smoke tests de rutas web con la autenticacion global habilitada."""
from __future__ import annotations

import pytest

from tests.auth_helpers import authenticate_test_client
from verificador.web import create_app


@pytest.fixture
def client():
    app = create_app()
    app.config["TESTING"] = True
    client = app.test_client()
    authenticate_test_client(app, client)
    return client


def test_home_requires_authentication():
    app = create_app()
    app.config["TESTING"] = True
    resp = app.test_client().get("/")
    assert resp.status_code == 401
    assert "Basic" in resp.headers["WWW-Authenticate"]


def test_home_loads(client):
    resp = client.get("/")
    assert resp.status_code == 200


def test_health(client):
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.get_json()["ok"] is True


def test_robots_txt(client):
    resp = client.get("/robots.txt")
    assert resp.status_code == 200


def test_analizar_page_loads(client):
    resp = client.get("/analizar")
    assert resp.status_code == 200


def test_como_usar_redirects_to_guia(client):
    resp = client.get("/como-usar", follow_redirects=False)
    assert resp.status_code == 302
    assert resp.headers["Location"] == "/guia"


def test_sobre_loads(client):
    resp = client.get("/sobre")
    assert resp.status_code == 200


def test_unknown_route_is_404(client):
    resp = client.get("/esto-no-existe-123")
    assert resp.status_code == 404


def test_serie10_muestra_fe_de_erratas_si_hay_revision_v6(client):
    html = client.get("/serie10").get_data(as_text=True)
    if "sin_dato_confirmado" not in html:
        pytest.skip("sin revision humana V6 cargada en este entorno")
    assert "Fe de erratas de la ponencia" in html
    assert "77 de 403 (19%)" in html
