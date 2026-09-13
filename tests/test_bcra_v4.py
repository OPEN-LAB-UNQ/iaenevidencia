from __future__ import annotations

from verificador.validators.bcra import _record_from_response


def test_parses_v4_nested_detail():
    data = {
        "status": 200,
        "results": [
            {
                "idVariable": 4,
                "detalle": [
                    {"fecha": "2026-08-28", "valor": 1518.25},
                    {"fecha": "2026-08-31", "valor": 1531.51},
                ],
            }
        ],
    }

    record = _record_from_response(4, "2026-08-31", data)

    assert record is not None
    assert record.variable_id == 4
    assert record.fecha == "2026-08-31"
    assert record.valor == 1531.51


def test_uses_latest_available_business_day():
    data = {
        "status": 200,
        "results": [
            {
                "idVariable": 1,
                "detalle": [
                    {"fecha": "2026-05-28", "valor": 41000},
                    {"fecha": "2026-05-29", "valor": 42000},
                ],
            }
        ],
    }

    record = _record_from_response(1, "2026-05-31", data)

    assert record is not None
    assert record.fecha == "2026-05-29"
    assert record.valor == 42000.0


def test_ignores_values_after_requested_date():
    data = {
        "status": 200,
        "results": [
            {
                "idVariable": 15,
                "detalle": [
                    {"fecha": "2026-05-29", "valor": 100},
                    {"fecha": "2026-06-01", "valor": 200},
                ],
            }
        ],
    }

    record = _record_from_response(15, "2026-05-31", data)

    assert record is not None
    assert record.fecha == "2026-05-29"
    assert record.valor == 100.0


def test_accepts_legacy_flat_shape_for_defensive_compatibility():
    data = {"status": 200, "results": [{"fecha": "2026-08-31", "valor": 99.5}]}

    record = _record_from_response(1, "2026-08-31", data)

    assert record is not None
    assert record.fecha == "2026-08-31"
    assert record.valor == 99.5


def test_returns_none_for_empty_or_invalid_payload():
    assert _record_from_response(1, "2026-08-31", {"results": []}) is None
    assert (
        _record_from_response(
            1,
            "2026-08-31",
            {"results": [{"idVariable": 1, "detalle": [{"fecha": "2026-08-31", "valor": "x"}]}]},
        )
        is None
    )
