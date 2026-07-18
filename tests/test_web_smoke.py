"""
Smoke tests de las rutas web: solo lectura, no dependen de que las
API keys de LLM esten configuradas (el sitio es publico, sin login).
"""
from __future__ import annotations

import pytest

from verificador.web import create_app


@pytest.fixture
def client():
    app = create_app()
    app.config["TESTING"] = True
    return app.test_client()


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
