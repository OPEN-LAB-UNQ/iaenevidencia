"""Un GET con ?auto=1 no debe ejecutar corridas pagas salvo desde el alert runner.

Regresion del incidente del 27/08/2026: siete corridas se dispararon al
navegar enlaces con auto=1 (ver CHANGELOG 2026-09-20, seccion 3).
"""
from __future__ import annotations

import pytest

import verificador.web as web
from tests.auth_helpers import authenticate_test_client


class _CorridaEjecutada(Exception):
    pass


@pytest.fixture
def client(monkeypatch):
    def fake_run(coro):
        coro.close()
        raise _CorridaEjecutada()

    monkeypatch.setattr(web.asyncio, "run", fake_run)
    app = web.create_app()
    app.config["TESTING"] = True
    client = app.test_client()
    authenticate_test_client(app, client)
    return client


def test_get_auto_desde_navegador_no_ejecuta(client):
    resp = client.get("/analizar?tema=Tema+de+prueba&auto=1", headers={"User-Agent": "Mozilla/5.0"})
    assert resp.status_code == 200
    assert "Confirma para consultar modelos" in resp.get_data(as_text=True)


def test_get_auto_con_ua_del_runner_via_proxy_no_ejecuta(client):
    resp = client.get(
        "/analizar?tema=Tema+de+prueba&auto=1",
        headers={"User-Agent": "IAEvidenciaAlertRunner/1.0", "X-Forwarded-For": "203.0.113.7"},
    )
    assert resp.status_code == 200
    assert "Confirma para consultar modelos" in resp.get_data(as_text=True)


def test_get_auto_del_runner_directo_si_ejecuta(client):
    with pytest.raises(_CorridaEjecutada):
        client.get(
            "/analizar?tema=Tema+de+prueba&auto=1",
            headers={"User-Agent": "IAEvidenciaAlertRunner/1.0 human-supervised"},
        )


def test_enlaces_de_interfaz_no_llevan_auto(client):
    for path in ("/alertas", "/historial"):
        html = client.get(path).get_data(as_text=True)
        assert "auto=1" not in html
