from __future__ import annotations

import pytest
from verificador.extractor import ClaimExtractor


@pytest.fixture
def ext():
    return ClaimExtractor(None)


def test_mensual_coma_decimal(ext):
    claims = ext._extract_locally("La inflacion de mayo de 2024 fue de 4,2%.")
    assert len(claims) == 1
    assert claims[0].value == 4.2
    assert claims[0].period == "2024-05"
    assert claims[0].metric == "inflacion_mensual"


def test_mensual_punto_decimal(ext):
    claims = ext._extract_locally("En enero de 2024 la inflacion fue 20.6%.")
    assert any(c.value == 20.6 and c.period == "2024-01" for c in claims)


def test_interanual_detectado(ext):
    claims = ext._extract_locally("La inflacion interanual de mayo de 2024 fue 276,4%.")
    assert any(c.metric == "inflacion_interanual" for c in claims)


def test_anual_detectado(ext):
    claims = ext._extract_locally("La variacion anual de junio de 2024 fue 271,5%.")
    assert any(c.metric == "inflacion_interanual" for c in claims)


def test_dedupe_mismo_valor(ext):
    claims = ext._extract_locally("En mayo de 2024 fue 4,2%. Ese mes fue 4,2%.")
    assert len(claims) == 1


def test_sin_periodo_no_extrae(ext):
    claims = ext._extract_locally("La inflacion fue de 4,2% este año.")
    assert claims == []


def test_ese_mes_hereda_periodo(ext):
    claims = ext._extract_locally("En mayo de 2024 la inflacion fue 4,2%. Ese mes fue muy alto.")
    assert all(c.period == "2024-05" for c in claims)


def test_dicho_mes_hereda_periodo(ext):
    claims = ext._extract_locally("En enero de 2024 fue 20,6%. Dicho mes marcó el pico.")
    assert all(c.period == "2024-01" for c in claims)


def test_multiples_meses(ext):
    text = "En abril de 2024 fue 8,8%. En mayo de 2024 fue 4,2%."
    claims = ext._extract_locally(text)
    periods = {c.period for c in claims}
    assert "2024-04" in periods
    assert "2024-05" in periods


def test_setiembre_alias(ext):
    claims = ext._extract_locally("En setiembre de 2024 la inflacion fue 3,5%.")
    assert any(c.period == "2024-09" for c in claims)


def test_fallback_sin_provider_no_falla(ext):
    import asyncio
    result = asyncio.run(ext.extract("Texto sin claims numericos."))
    assert isinstance(result, list)
