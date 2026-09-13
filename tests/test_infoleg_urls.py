from __future__ import annotations

from verificador.argentina_apis import ARGENTINA_API_SOURCES
from verificador.data_sources import INFOLEG_FACTS, INFOLEG_SOURCE_URL
from verificador.validators.infoleg import (
    INFOLEG_SEARCH_URL,
    _normalize_law_ref,
    infoleg_request_headers,
)


def test_infoleg_default_points_to_working_search_route():
    expected = "https://servicios.infoleg.gob.ar/infolegInternet/buscar.do"
    assert INFOLEG_SOURCE_URL == expected
    assert INFOLEG_SEARCH_URL == expected


def test_infoleg_catalog_has_no_blocked_homepage_links():
    blocked_homepages = {
        "https://servicios.infoleg.gob.ar",
        "https://servicios.infoleg.gob.ar/",
        "http://servicios.infoleg.gob.ar",
        "http://servicios.infoleg.gob.ar/",
    }
    assert all(fact["source_url"] not in blocked_homepages for fact in INFOLEG_FACTS)


def test_infoleg_source_catalog_uses_search_route():
    source = next(item for item in ARGENTINA_API_SOURCES if item.id == "infoleg_normativa")
    assert source.base_url == INFOLEG_SOURCE_URL
    assert source.docs_url == INFOLEG_SOURCE_URL


def test_infoleg_automated_requests_identify_the_application():
    headers = infoleg_request_headers()
    assert headers["User-Agent"].startswith("IAEnEvidencia/")
    assert "https://iaenevidencia.entornodepruebas.com.ar" in headers["User-Agent"]


def test_infoleg_normalizes_plain_and_dotted_law_numbers():
    assert _normalize_law_ref("Ley 25326") == "ley 25326"
    assert _normalize_law_ref("Ley 25.326") == "ley 25326"
    assert _normalize_law_ref("Ley N° 25.326") == "ley 25326"
