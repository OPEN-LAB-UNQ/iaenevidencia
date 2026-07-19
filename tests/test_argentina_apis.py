from __future__ import annotations

from verificador.argentina_apis import (
    ARGENTINA_API_SOURCES,
    api_status_counts,
    match_argentina_apis,
)


def test_sources_have_unique_ids():
    ids = [source.id for source in ARGENTINA_API_SOURCES]
    assert len(ids) == len(set(ids))


def test_sources_not_empty():
    assert len(ARGENTINA_API_SOURCES) >= 5


def test_match_by_keyword_bcra():
    matches = match_argentina_apis("cual es el valor del dolar oficial hoy")
    assert any(source.id == "bcra_principales_variables" for source in matches)


def test_match_by_keyword_georef():
    matches = match_argentina_apis("poblacion de la provincia de Buenos Aires")
    assert any(source.id == "georef_ar" for source in matches)


def test_match_empty_topic_returns_empty():
    assert match_argentina_apis("") == []
    assert match_argentina_apis(None) == []


def test_match_unrelated_topic_returns_empty():
    assert match_argentina_apis("receta de pastel de papas") == []


def test_match_is_case_insensitive():
    matches_lower = match_argentina_apis("inflacion y desempleo")
    matches_upper = match_argentina_apis("INFLACION Y DESEMPLEO")
    assert {s.id for s in matches_lower} == {s.id for s in matches_upper}


def test_api_status_counts_sums_to_total():
    counts = api_status_counts()
    assert sum(counts.values()) == len(ARGENTINA_API_SOURCES)
