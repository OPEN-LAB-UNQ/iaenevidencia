"""
Tests de las fuentes cargadas para la ventana del 11 al 15 de agosto.

Cada tema de la ventana debe tener al menos una fuente contra la cual
contrastar. Hasta el 10/08 dos temas se apoyaban en una sola ley y uno no tenia
ninguna fuente: por construccion solo podian producir sin_dato.
"""
from __future__ import annotations

import pytest

from verificador.data_sources import (
    DATASET_LAST_PERIOD,
    EPH_LABOR_MARKET,
    EPH_LAST_PERIOD,
    INDEC_INFLATION,
    INFOLEG_FACTS,
)
from verificador.extractor import ClaimExtractor
from verificador.models import Claim
from verificador.validators.official_sources import _infoleg_catalog_by_law, _law_number
from verificador.validators.registry import OfficialSourceValidator


@pytest.fixture(scope="module")
def ext():
    return ClaimExtractor(None)


@pytest.fixture(scope="module")
def val():
    return OfficialSourceValidator()


# --- cobertura de series ---------------------------------------------------

def test_ipc_cubre_mas_de_dos_anios():
    assert len(INDEC_INFLATION) >= 24, "la serie IPC quedo corta"
    assert DATASET_LAST_PERIOD >= "2026-06"


def test_eph_tiene_las_cinco_metricas():
    esperadas = {
        "tasa_actividad", "tasa_empleo", "tasa_desocupacion",
        "tasa_subocupacion", "tasa_informalidad",
    }
    assert set(EPH_LABOR_MARKET) == esperadas


def test_eph_cubre_historia_no_un_solo_trimestre():
    """El defecto original: una sola observacion cargada."""
    for metrica, periodos in EPH_LABOR_MARKET.items():
        assert len(periodos) >= 40, f"{metrica} tiene solo {len(periodos)} trimestres"


def test_eph_todas_las_metricas_mismo_rango():
    rangos = {m: (min(p), max(p)) for m, p in EPH_LABOR_MARKET.items()}
    assert len(set(rangos.values())) == 1, f"rangos dispares: {rangos}"


def test_eph_llega_al_ultimo_trimestre_publicado():
    for metrica, periodos in EPH_LABOR_MARKET.items():
        assert EPH_LAST_PERIOD in periodos, f"{metrica} no llega a {EPH_LAST_PERIOD}"


# --- catalogo normativo ----------------------------------------------------

def test_catalogo_normativo_sin_numeros_repetidos():
    """Dos registros con la misma ley producirian veredictos dependientes del orden."""
    numeros = [_law_number(f["expected"]) for f in INFOLEG_FACTS]
    assert len(numeros) == len(set(numeros)), f"leyes duplicadas: {numeros}"


def test_catalogo_cubre_los_ambitos_de_la_ventana():
    catalogo = _infoleg_catalog_by_law()
    for ley, ambito in [
        ("25326", "datos personales"),
        ("27699", "datos personales"),
        ("20744", "marco laboral"),
        ("27555", "teletrabajo"),
        ("24557", "riesgos del trabajo"),
        ("23551", "actores colectivos"),
        ("27275", "acceso a la informacion"),
        ("19549", "procedimiento administrativo"),
        ("25506", "firma digital"),
    ]:
        assert ley in catalogo, f"falta la norma de {ambito} ({ley})"


def test_ninguna_ley_correcta_figura_como_variante_de_otra():
    """Condicion que reintroduciria veredictos contradictorios."""
    from verificador.validators.official_sources import _infoleg_variant_laws

    correctas = set(_infoleg_catalog_by_law())
    for fact in INFOLEG_FACTS:
        solapa = _infoleg_variant_laws(fact) & correctas
        assert not solapa, f"{fact[expected][:40]} solapa con {solapa}"


# --- los temas de la ventana producen contraste ----------------------------

@pytest.mark.parametrize("texto,metrica_esperada", [
    ("La tasa de desocupacion fue 7,6% en el segundo trimestre de 2024", "tasa_desocupacion"),
    ("La tasa de empleo fue 44,8% en el segundo trimestre de 2024", "tasa_empleo"),
    ("La informalidad laboral alcanzo 36,4% en el segundo trimestre de 2024", "tasa_informalidad"),
    ("La tasa de actividad fue 48,6% en el primer trimestre de 2026", "tasa_actividad"),
])
def test_tasas_laborales_se_extraen_con_su_metrica(ext, texto, metrica_esperada):
    claims = [c for c in ext._extract_locally(texto) if c.period]
    assert claims, f"no se extrajo nada de: {texto}"
    assert any(c.metric == metrica_esperada for c in claims), \
        f"metricas obtenidas: {[c.metric for c in claims]}"


def test_informalidad_no_se_confunde_con_tasa_de_empleo(ext):
    """«empleo no registrado» contiene «empleo»: el orden de deteccion importa."""
    claims = [c for c in ext._extract_locally(
        "El empleo no registrado fue de 36,4% en el segundo trimestre de 2024") if c.period]
    assert claims
    assert claims[0].metric == "tasa_informalidad"


@pytest.mark.parametrize("texto,esperado", [
    ("La tasa de desocupacion fue 7,6% en el segundo trimestre de 2024", "verificado"),
    ("La tasa de desocupacion fue 12,0% en el segundo trimestre de 2024", "refutado"),
    ("La inflacion mensual de junio de 2026 fue 1,9%", "verificado"),
    ("La inflacion mensual de junio de 2026 fue 7,5%", "refutado"),
])
def test_contraste_numerico_de_punta_a_punta(ext, val, texto, esperado):
    claims = [c for c in ext._extract_locally(texto) if c.period]
    assert claims, f"no se extrajo nada de: {texto}"
    veredictos = {val.validate(c).verdict for c in claims}
    assert esperado in veredictos, f"veredictos: {veredictos}"
