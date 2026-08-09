"""
Tests del clasificador que separa evidencia numerica de coincidencia nominal.

Sobre las primeras 961 filas de iae_model_claims, verdict=verificado agrupaba
222 coincidencias de numero de ley, 7 identificaciones de organismo y CERO
contrastes numericos. Estos tests fijan esa separacion.
"""
from __future__ import annotations

import pytest

from verificador.verification_kind import (
    ALL_KINDS,
    EVIDENCIA_NUMERICA,
    NOMINAL_FUENTE,
    NOMINAL_NORMATIVO,
    NUMERICO,
    SIN_CONTRASTE,
    classify,
)


def test_sin_dato_siempre_es_sin_contraste():
    assert classify("sin_dato") == SIN_CONTRASTE
    assert classify("sin_dato", metric="norma") == SIN_CONTRASTE
    assert classify("sin_dato", expected_value=4.2, observed_value=4.2) == SIN_CONTRASTE


def test_contraste_numerico_requiere_ambos_valores():
    assert classify("verificado", expected_value=4.2, observed_value=4.2) == NUMERICO
    assert classify("refutado", expected_value=4.2, observed_value=9.0) == NUMERICO


def test_sin_valor_de_fuente_no_es_numerico():
    """El caso real: el modelo dio un numero pero la fuente no aporto nada."""
    kind = classify("verificado", metric="norma", observed_value=25326.0)
    assert kind != NUMERICO
    assert kind == NOMINAL_NORMATIVO


def test_coincidencia_de_ley_es_nominal_normativo():
    assert classify("verificado", source_type="verificado-contra-fuente", metric="norma") == NOMINAL_NORMATIVO
    assert classify("refutado", source_type="verificado-contra-fuente", metric="norma") == NOMINAL_NORMATIVO
    assert classify("verificado", metric="boletin_oficial") == NOMINAL_NORMATIVO


def test_identificar_el_organismo_es_nominal_fuente():
    kind = classify(
        "verificado",
        source_type="fuente-oficial-publica-serie-identificada",
        metric="monetaria",
    )
    assert kind == NOMINAL_FUENTE
    assert kind not in EVIDENCIA_NUMERICA


def test_solo_numerico_cuenta_como_evidencia_numerica():
    assert EVIDENCIA_NUMERICA == {NUMERICO}
    for kind in (NOMINAL_NORMATIVO, NOMINAL_FUENTE, SIN_CONTRASTE):
        assert kind not in EVIDENCIA_NUMERICA


def test_toda_salida_es_una_categoria_conocida():
    casos = [
        ("verificado", None, None, None, None),
        ("verificado", "verificado-contra-fuente", "norma", None, 25326.0),
        ("refutado", "verificado-contra-fuente", "norma", None, 20744.0),
        ("sin_dato", "fuente-candidata-integrada", "revision_publica_v2", None, None),
        ("verificado", "fuente-oficial-publica-serie-identificada", "monetaria", None, None),
        ("verificado", None, "inflacion_mensual", 1.9, 1.9),
    ]
    for verdict, stype, metric, expected, observed in casos:
        assert classify(verdict, stype, metric, expected, observed) in ALL_KINDS
