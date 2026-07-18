from __future__ import annotations

import pytest
from verificador.models import Claim
from verificador.validators.indec import IndecInflationValidator


def _claim(period, value, metric="inflacion_mensual"):
    return Claim(text="test", topic="inflacion", value=value, unit="porcentaje", period=period, metric=metric)


def test_verificado():
    result = IndecInflationValidator().validate(_claim("2024-05", 4.2))
    assert result.verdict == "verificado"
    assert result.confidence == 0.95


def test_refutado():
    result = IndecInflationValidator().validate(_claim("2024-05", 9.0))
    assert result.verdict == "refutado"
    assert result.confidence == 0.9


def test_sin_dato_periodo_desconocido():
    result = IndecInflationValidator().validate(_claim("2020-01", 4.2))
    assert result.verdict == "sin_dato"
    assert result.confidence == 0.0


def test_sin_dato_valor_nulo():
    claim = Claim(text="test", topic="inflacion", period="2024-05")
    result = IndecInflationValidator().validate(claim)
    assert result.verdict == "sin_dato"


def test_sin_dato_periodo_futuro():
    result = IndecInflationValidator().validate(_claim("2099-01", 2.0))
    assert result.verdict == "sin_dato"
    assert "posterior" in result.explanation.lower() or "actualiz" in result.explanation.lower()


def test_can_validate_con_periodo():
    assert IndecInflationValidator().can_validate(_claim("2024-05", 4.2)) is True


def test_can_validate_sin_periodo():
    assert IndecInflationValidator().can_validate(Claim(text="test", topic="inflacion")) is False


def test_can_validate_otro_topico():
    assert IndecInflationValidator().can_validate(Claim(text="test", topic="otro", period="2024-05")) is False


def test_tolerancia_custom_dentro():
    result = IndecInflationValidator(tolerance=0.5).validate(_claim("2024-05", 4.5))
    assert result.verdict == "verificado"


def test_tolerancia_custom_fuera():
    result = IndecInflationValidator(tolerance=0.1).validate(_claim("2024-05", 4.5))
    assert result.verdict == "refutado"


def test_interanual_verificado():
    result = IndecInflationValidator().validate(_claim("2024-05", 276.4, "inflacion_interanual"))
    assert result.verdict == "verificado"


def test_interanual_refutado():
    result = IndecInflationValidator().validate(_claim("2024-05", 100.0, "inflacion_interanual"))
    assert result.verdict == "refutado"
