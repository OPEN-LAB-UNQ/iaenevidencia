"""
Tests del reconocimiento de periodos trimestrales.

Los casos provienen de lineas reales que el extractor no capturo en las
corridas del 9 de agosto de 2026. El patron vigente hasta entonces exigia el
ordinal ANTES de la palabra trimestre, de modo que perdia los numerales romanos
y la forma pospuesta, ambas de uso corriente en publicaciones oficiales.

Alcance deliberadamente acotado: de 15 lineas datables no capturadas en ese
ensayo, solo 4 eran tasas laborales trimestrales, el unico grupo con serie
cargada detras. Las otras 11 -- presupuestos, cantidades de casos, porcentajes
de encuesta -- siguen sin extraerse a proposito: sin patron de oro solo
agregarian sin_dato al denominador.
"""
from __future__ import annotations

import pytest

from verificador.extractor import QUARTER_WORDS, ClaimExtractor


@pytest.fixture(scope="module")
def ext():
    return ClaimExtractor(None)


def periodo(ext, texto):
    return ext._quarter_period_in_text(texto.lower())


# --- casos observados que se perdian ---------------------------------------

def test_romano_pospuesto(ext):
    """Caso textual del 09/08: la linea de ollama sobre desempleo."""
    linea = "La tasa de desempleo promedio mensual en Argentina fue del 8,5% en el trimestre I de 2023"
    assert periodo(ext, linea) == "2023-Q1"


@pytest.mark.parametrize("texto,esperado", [
    ("trimestre I de 2023", "2023-Q1"),
    ("trimestre II de 2024", "2024-Q2"),
    ("trimestre III de 2025", "2025-Q3"),
    ("trimestre IV de 2026", "2026-Q4"),
    ("trimestre 1 de 2023", "2023-Q1"),
    ("I trimestre de 2023", "2023-Q1"),
    ("IV trimestre del 2024", "2024-Q4"),
])
def test_formas_nuevas(ext, texto, esperado):
    assert periodo(ext, texto) == esperado


# --- las formas que ya andaban no se rompen --------------------------------

@pytest.mark.parametrize("texto,esperado", [
    ("primer trimestre de 2023", "2023-Q1"),
    ("segundo trimestre de 2024", "2024-Q2"),
    ("tercer trimestre de 2022", "2022-Q3"),
    ("cuarto trimestre de 2025", "2025-Q4"),
    ("1er trimestre de 2026", "2026-Q1"),
    ("2026-Q1", "2026-Q1"),
    ("2026 q2", "2026-Q2"),
])
def test_formas_previas_siguen_andando(ext, texto, esperado):
    assert periodo(ext, texto) == esperado


# --- no puede volverse laxo ------------------------------------------------

@pytest.mark.parametrize("texto", [
    "La reunion fue importante y util",
    "El informe de 2023 menciona varias cosas",
    "Se aprobo en junio de 2023 la guia correspondiente",
    "El indice i de referencia subio en 2024",
])
def test_sin_trimestre_no_inventa_periodo(ext, texto):
    assert periodo(ext, texto) is None


def test_romanos_solo_cuentan_junto_a_trimestre(ext):
    """i, ii, iii y iv son palabras frecuentes: no deben disparar por si solas."""
    assert periodo(ext, "el articulo iv de 2023 establece") is None


def test_el_mapa_cubre_los_cuatro_trimestres():
    assert set(QUARTER_WORDS.values()) == {"Q1", "Q2", "Q3", "Q4"}
    for romano, esperado in (("i", "Q1"), ("ii", "Q2"), ("iii", "Q3"), ("iv", "Q4")):
        assert QUARTER_WORDS[romano] == esperado
