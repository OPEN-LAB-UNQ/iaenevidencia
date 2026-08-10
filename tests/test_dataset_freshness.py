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

import re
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


# ---------------------------------------------------------------------------
# Serie EPH (mercado de trabajo). Agregada el 09/08/2026, mismo dia en que se
# cargo la fuente: repite la estructura de tabla local hardcodeada que dejo al
# validador de inflacion 14 meses sin poder verificar nada. Se le pone guardia
# desde el principio en vez de esperar a que envejezca.
# ---------------------------------------------------------------------------

from verificador.data_sources import EPH_LABOR_MARKET, EPH_LAST_PERIOD  # noqa: E402

# INDEC publica la EPH de un trimestre unos tres meses despues de cerrado.
# Dos trimestres de atraso ya significa que la tabla dejo de actualizarse.
MAX_LAG_QUARTERS = 2


def _quarter_end_month(period: str) -> tuple[int, int]:
    year, quarter = period.split("-Q")
    return int(year), int(quarter) * 3


def _quarters_behind(period: str, today: date) -> float:
    year, end_month = _quarter_end_month(period)
    months = (today.year - year) * 12 + (today.month - end_month)
    return months / 3


def test_serie_eph_no_esta_desactualizada():
    lag = _quarters_behind(EPH_LAST_PERIOD, date.today())
    assert lag <= MAX_LAG_QUARTERS, (
        f"La serie EPH termina en {EPH_LAST_PERIOD}, {lag:.1f} trimestres atras. "
        f"Con este atraso el validador laboral devuelve sin_dato para todo claim "
        f"de coyuntura, igual que le paso a INDEC_INFLATION entre 2025 y 2026. "
        f"Actualizar EPH_LABOR_MARKET en verificador/data_sources.py."
    )


def test_todas_las_metricas_eph_cubren_los_mismos_periodos():
    """Una metrica que se queda atras crea verificabilidad despareja y silenciosa."""
    por_metrica = {m: set(p) for m, p in EPH_LABOR_MARKET.items()}
    referencia = set().union(*por_metrica.values())
    incompletas = {m: sorted(referencia - p) for m, p in por_metrica.items() if p != referencia}
    assert not incompletas, f"Metricas EPH con periodos faltantes: {incompletas}"


def test_periodos_eph_bien_formados():
    for metrica, periodos in EPH_LABOR_MARKET.items():
        for periodo in periodos:
            assert re.fullmatch(r"\d{4}-Q[1-4]", periodo), (
                f"{metrica} tiene un periodo mal formado: {periodo}"
            )


def test_valores_eph_son_porcentajes_plausibles():
    for metrica, periodos in EPH_LABOR_MARKET.items():
        for periodo, valor in periodos.items():
            assert 0 < float(valor) < 100, f"{metrica} {periodo} = {valor}, fuera de rango"


def test_eph_valida_su_ultimo_periodo_de_punta_a_punta():
    """El camino numerico laboral tiene que producir un veredicto, no sin_dato."""
    from verificador.validators.eph import IndecEphLaborValidator

    metrica = "tasa_desocupacion"
    esperado = EPH_LABOR_MARKET[metrica][EPH_LAST_PERIOD]
    claim = Claim(
        text="test",
        topic="mercado_trabajo",
        value=esperado,
        unit="porcentaje",
        period=EPH_LAST_PERIOD,
        metric=metrica,
    )
    result = IndecEphLaborValidator().validate(claim)
    assert result.verdict == "verificado", (
        f"El ultimo trimestre EPH ({EPH_LAST_PERIOD}) no se verifica contra si mismo: "
        f"{result.explanation}"
    )
