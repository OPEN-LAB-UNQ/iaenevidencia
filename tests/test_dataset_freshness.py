"""
Guardia de frescura del dataset local de INDEC.

Contexto: hasta agosto de 2026 la tabla INDEC_INFLATION quedo congelada en
2025-05 durante ~14 meses sin que nada fallara. Los tests de validators usan
periodos historicos hardcodeados (2024-05), asi que pasaban en verde mientras
en produccion cada claim de coyuntura caia en "sin_dato: el periodo es
posterior al ultimo dato cargado".

Estos tests existen para que esa situacion vuelva a ser ruidosa.
"""
from __future__ import annotations

from datetime import date

import pytest

from verificador.data_sources import DATASET_LAST_PERIOD, INDEC_INFLATION
from verificador.models import Claim
from verificador.validators.indec import IndecInflationValidator

# INDEC publica el IPC de un mes a mediados del mes siguiente. Un atraso de
# 1-2 meses es normal; 3 o mas significa que el dataset dejo de actualizarse.
MAX_LAG_MONTHS = 3


def _months_between(period: str, today: date) -> int:
    year, month = (int(part) for part in period.split("-"))
    return (today.year - year) * 12 + (today.month - month)


def test_dataset_indec_no_esta_desactualizado():
    lag = _months_between(DATASET_LAST_PERIOD, date.today())
    assert lag <= MAX_LAG_MONTHS, (
        f"El dataset local de INDEC termina en {DATASET_LAST_PERIOD}, "
        f"{lag} meses atras. Con este atraso el validador devuelve sin_dato "
        f"para todo claim de coyuntura y la verificabilidad medida se vuelve "
        f"ficticia. Correr: python scripts/update_indec_series.py"
    )


def test_periodos_consecutivos_sin_huecos():
    periods = sorted(INDEC_INFLATION)
    expected = []
    year, month = (int(p) for p in periods[0].split("-"))
    for _ in range(len(periods)):
        expected.append(f"{year:04d}-{month:02d}")
        month += 1
        if month == 13:
            year, month = year + 1, 1
    assert periods == expected, "Hay huecos en la serie IPC cargada"


def test_valida_un_periodo_reciente_de_punta_a_punta():
    """El camino numerico real tiene que producir un veredicto, no sin_dato."""
    record = INDEC_INFLATION[DATASET_LAST_PERIOD]
    claim = Claim(
        text="test",
        topic="inflacion",
        value=record.monthly_pct,
        unit="porcentaje",
        period=DATASET_LAST_PERIOD,
        metric="inflacion_mensual",
    )
    result = IndecInflationValidator().validate(claim)
    assert result.verdict == "verificado", (
        f"El ultimo periodo cargado ({DATASET_LAST_PERIOD}) no se puede "
        f"verificar contra si mismo: {result.explanation}"
    )
    assert result.source_type == "verificado-contra-fuente"


def test_periodo_reciente_incorrecto_se_refuta():
    record = INDEC_INFLATION[DATASET_LAST_PERIOD]
    claim = Claim(
        text="test",
        topic="inflacion",
        value=record.monthly_pct + 5.0,
        unit="porcentaje",
        period=DATASET_LAST_PERIOD,
        metric="inflacion_mensual",
    )
    result = IndecInflationValidator().validate(claim)
    assert result.verdict == "refutado"
