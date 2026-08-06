"""Tests de regresion sobre las constantes de fecha de la Serie V1 / calibracion / Serie 10.

Se agregaron despues del incidente del 2026-08-06: el script de export de metricas
no filtraba por fecha y mezclaba Serie V1 cerrada con datos posteriores. Estos tests
existen para que un futuro cambio de fechas (como la reclasificacion del 5 de agosto
como segundo dia de calibracion) no pueda desincronizar las constantes en silencio.
"""
from __future__ import annotations

import re
from pathlib import Path

WEB_PY = Path(__file__).resolve().parent.parent / "verificador" / "web.py"
EXPORT_PY = Path(__file__).resolve().parent.parent / "scripts" / "export_methodology_metrics.py"


def _extract_date_constants(source: str) -> dict[str, tuple[int, int, int]]:
    pattern = re.compile(r"(\w+)\s*=\s*date\((\d+),\s*(\d+),\s*(\d+)\)")
    return {name: (int(y), int(m), int(d)) for name, y, m, d in pattern.findall(source)}


def test_serie10_window_length_matches_serie10_days():
    """serie10_end - serie_v2_start + 1 dia debe coincidir con serie10_days.

    Si alguien mueve el inicio o el fin de la Serie 10 sin actualizar el otro
    extremo (como casi pasa al reclasificar el 5 de agosto), este test debe fallar.
    """
    from datetime import date

    source = WEB_PY.read_text(encoding="utf-8")
    constants = _extract_date_constants(source)

    assert "serie_v2_start" in constants, "no se encontro serie_v2_start en web.py"
    assert "serie10_end" in constants, "no se encontro serie10_end en web.py"

    days_match = re.search(r"serie10_days\s*=\s*(\d+)", source)
    assert days_match, "no se encontro serie10_days en web.py"
    serie10_days = int(days_match.group(1))

    start = date(*constants["serie_v2_start"])
    end = date(*constants["serie10_end"])
    actual_days = (end - start).days + 1

    assert actual_days == serie10_days, (
        f"serie_v2_start={start} a serie10_end={end} son {actual_days} dias, "
        f"pero serie10_days={serie10_days}. Las tres constantes deben quedar consistentes."
    )


def test_calibracion_termina_antes_de_serie10():
    """serie_v2_calibration_end debe ser el dia anterior a serie_v2_start."""
    from datetime import date, timedelta

    source = WEB_PY.read_text(encoding="utf-8")
    constants = _extract_date_constants(source)

    assert "serie_v2_calibration_end" in constants, (
        "no se encontro serie_v2_calibration_end en web.py "
        "(si se renombro, actualizar este test)"
    )
    assert "serie_v2_start" in constants

    calibration_end = date(*constants["serie_v2_calibration_end"])
    serie10_start = date(*constants["serie_v2_start"])

    assert calibration_end + timedelta(days=1) == serie10_start, (
        f"calibration_end={calibration_end} deberia ser el dia anterior "
        f"a serie_v2_start={serie10_start}"
    )


def test_export_script_filtra_por_fecha_de_corte():
    """El export de metricas V1 debe excluir reportes posteriores al corte.

    Este es el bug concreto del 2026-08-06: la query sumaba toda la tabla
    sin WHERE de fecha. Si alguien vuelve a sacar el filtro, este test debe fallar.
    """
    source = EXPORT_PY.read_text(encoding="utf-8")
    assert "r.created_at <" in source or "r.created_at <=" in source, (
        "el export de metricas V1 no tiene filtro de fecha sobre iae_reports/"
        "iae_model_claims - sin esto, 'Serie V1' termina siendo 'toda la base'."
    )
