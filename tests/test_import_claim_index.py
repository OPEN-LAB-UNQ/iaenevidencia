"""El importador a PostgreSQL identifica cada claim por su posicion.

Regresion (CHANGELOG 2026-09-20): con unicidad por md5(claim_text), una
oracion con dos metricas perdia su segundo claim; faltaban 367 en la base.
"""
from __future__ import annotations

import json

from scripts.import_reports_to_postgres import build_sql, claim_insert_statement


def _claim(value: float, verdict: str) -> dict:
    return {
        "claim": "La tasa de actividad fue del 48,4% y la de empleo del 45,3%",
        "verdict": verdict,
        "model_value": value,
        "metric": "tasa",
    }


def test_claims_con_el_mismo_texto_generan_dos_inserts(tmp_path):
    reports = tmp_path / "data" / "reports"
    reports.mkdir(parents=True)
    report = {
        "id": "a" * 32,
        "topic": "Empleo",
        "created_at": "21/08/2026 15:00",
        "models": [{"name": "deepseek", "text": "x"}],
        "verification": {
            "models": [{"name": "deepseek", "claims": [_claim(48.4, "verificado"), _claim(45.3, "refutado")]}]
        },
    }
    (reports / f"{report['id']}.json").write_text(json.dumps(report), encoding="utf-8")

    sql = build_sql(tmp_path)
    inserts = [line for line in sql.splitlines() if line.startswith("insert into iae_model_claims")]

    assert len(inserts) == 2
    assert "'deepseek', 0, " in inserts[0] and "'verificado'" in inserts[0]
    assert "'deepseek', 1, " in inserts[1] and "'refutado'" in inserts[1]
    assert "md5(claim_text)" not in sql.replace("idx_iae_context", "")


def test_insert_es_idempotente_por_posicion():
    statement = claim_insert_statement("b" * 32, "gemini", 3, _claim(1.0, "sin_dato"))
    assert statement.endswith("on conflict (report_id, model_name, claim_index) do nothing;")
