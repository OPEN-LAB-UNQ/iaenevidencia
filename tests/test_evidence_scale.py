"""
Tests del umbral de refutacion en evidence_scale.

Regla anterior: `if refuted: return E`, sin umbral. Un claim refutado de uno de
los cinco modelos, sobre 32 claims, calificaba el reporte entero como "Riesgoso
o refutado" igual que si estuviera refutado a la mitad.

evidence_scale vive anidada dentro de create_app() en web.py y no es importable,
asi que se testea la replica de scripts/recompute_series.py, que es la que se usa
para recomputar la serie. Los umbrales se leen del modulo para que un cambio en
web.py sin actualizar la replica quede visible.
"""
from __future__ import annotations

import pytest

from scripts.recompute_series import (
    REFUTATION_RISK_COUNT,
    REFUTATION_RISK_RATE,
    evidence_scale,
    evidence_scale_legacy,
)


def letter(public_index, verification_rate, refuted, verified, refutation_rate=0.0):
    return evidence_scale(public_index, verification_rate, refuted, verified, refutation_rate)["letter"]


# --- el caso que motivo el cambio ------------------------------------------

def test_una_refutacion_aislada_no_es_riesgo():
    """1 claim refutado sobre 32 = 3.1%. Antes daba E."""
    assert letter(60.0, 45.0, refuted=1, verified=12, refutation_rate=3.1) != "E"


def test_ese_mismo_caso_daba_E_con_la_escala_vieja():
    assert evidence_scale_legacy(60.0, 45.0, 1, 12)["letter"] == "E"


# --- el umbral si dispara --------------------------------------------------

def test_refutacion_sostenida_por_tasa_es_riesgo():
    assert letter(60.0, 45.0, refuted=5, verified=12, refutation_rate=REFUTATION_RISK_RATE) == "E"


def test_refutacion_sostenida_por_cantidad_es_riesgo():
    """Aun con tasa baja, varios claims refutados califican como riesgo."""
    assert letter(60.0, 45.0, refuted=REFUTATION_RISK_COUNT, verified=40, refutation_rate=2.0) == "E"


def test_justo_debajo_del_umbral_no_es_riesgo():
    assert letter(
        60.0, 45.0,
        refuted=REFUTATION_RISK_COUNT - 1,
        verified=40,
        refutation_rate=REFUTATION_RISK_RATE - 0.1,
    ) != "E"


# --- la refutacion sigue pesando -------------------------------------------

def test_una_refutacion_impide_el_grado_A():
    """Techo en B: no hay evidencia fuerte con claims refutados."""
    sin_refutar = letter(85.0, 70.0, refuted=0, verified=30)
    con_refutar = letter(85.0, 70.0, refuted=1, verified=30, refutation_rate=3.0)
    assert sin_refutar == "A"
    assert con_refutar == "B"


def test_sin_verificados_sigue_siendo_D():
    assert letter(20.0, 0.0, refuted=0, verified=0) == "D"


def test_escala_alta_sin_refutaciones_sigue_dando_A():
    assert letter(75.0, 65.0, refuted=0, verified=20) == "A"


@pytest.mark.parametrize("public_index,vr,verified,esperado", [
    (55.0, 40.0, 5, "B"),
    (40.0, 30.0, 5, "C"),
    (10.0, 5.0, 1, "C"),
])
def test_tramos_sin_refutacion_no_cambian(public_index, vr, verified, esperado):
    assert letter(public_index, vr, 0, verified) == esperado
