"""Tests de los chequeos de anclaje del auditor del extractor.

El anclaje es la unica parte de la auditoria que no depende de juicio humano,
asi que tiene que ser correcta: si dijera que un claim esta anclado cuando no
lo esta, taparia justamente los artefactos que se buscan.
"""
from __future__ import annotations

import pytest

from scripts.auditar_extractor import periodo_en_texto, valor_en_texto


# --- periodos mensuales ----------------------------------------------------

@pytest.mark.parametrize("texto", [
    "La inflacion de junio de 2026 fue 1,9%",
    "En junio de 2026 el IPC subio",
    "El dato de 06/2026 confirma la tendencia",
    "Segun el informe 2026-06 del INDEC",
])
def test_periodo_mensual_anclado(texto):
    assert periodo_en_texto("2026-06", texto) is True


def test_setiembre_como_variante():
    assert periodo_en_texto("2026-09", "en setiembre de 2026 la inflacion") is True


@pytest.mark.parametrize("texto", [
    "La inflacion de junio de 2023 fue alta",
    "En mayo de 2026 el IPC subio",
    "El mercado laboral se deterioro",
])
def test_periodo_mensual_no_anclado(texto):
    assert periodo_en_texto("2026-06", texto) is False


# --- periodos trimestrales -------------------------------------------------

@pytest.mark.parametrize("texto", [
    "La tasa del primer trimestre de 2026 fue 7,8%",
    "En el 1er trimestre de 2026 la desocupacion",
    "El dato 2026-Q1 del INDEC",
])
def test_periodo_trimestral_anclado(texto):
    assert periodo_en_texto("2026-Q1", texto) is True


def test_trimestre_de_otro_anio_no_ancla():
    assert periodo_en_texto("2026-Q1", "el primer trimestre de 2023 fue distinto") is False


def test_otro_trimestre_del_mismo_anio_no_ancla():
    assert periodo_en_texto("2026-Q1", "el tercer trimestre de 2026 mostro") is False


# --- el caso real que motivo la auditoria ----------------------------------

def test_artefacto_real_del_estudio_multiperspectiva():
    """El extractor asigno 2023-Q2 a una respuesta que solo hablaba de 2026."""
    texto = "La tasa de empleo del primer trimestre de 2026 fue de 44,8%"
    assert periodo_en_texto("2023-Q2", texto) is False


def test_anio_parseado_como_valor_no_ancla_como_porcentaje():
    """2026 aparece en el texto, pero como anio, no como valor de la metrica."""
    texto = "En junio de 2026 la inflacion mensual fue 1,9%"
    assert valor_en_texto(2026.0, texto) is True   # aparece literalmente
    assert valor_en_texto(1.9, texto) is True
    assert valor_en_texto(44.8, texto) is False


# --- valores ---------------------------------------------------------------

@pytest.mark.parametrize("valor,texto,esperado", [
    (1.9, "la inflacion fue 1,9%", True),
    (1.9, "la inflacion fue 1.9%", True),
    (7.8, "desocupacion de 7,8 por ciento", True),
    (44.8, "empleo de 44,8%", True),
    (2.2, "la inflacion fue 2,4%", False),
    (None, "sin cifras", False),
])
def test_valor_anclado(valor, texto, esperado):
    assert valor_en_texto(valor, texto) is esperado


def test_valor_no_confunde_subcadenas():
    """1,9 no debe darse por anclado porque el texto diga 41,9."""
    assert valor_en_texto(1.9, "la cifra fue 41,9%") is False
