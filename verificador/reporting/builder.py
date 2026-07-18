from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from tabulate import tabulate


def build_question_report(question_id: int, question: str, rows: list[dict[str, Any]], report_dir: Path) -> Path:
    report_dir.mkdir(parents=True, exist_ok=True)
    by_model: dict[str, dict[str, Any]] = {}
    for row in rows:
        model = row["model_name"]
        by_model.setdefault(model, {"responses": [], "claims": [], "score": {}})
        by_model[model]["responses"].append(
            {
                "run_index": row["run_index"],
                "text": row["response_text"],
            }
        )
        by_model[model]["claims"].append(
            {
                "claim": row["claim_text"],
                "period": row["period"],
                "metric": row["metric"],
                "value": row["value"],
                "verdict": row["verdict"],
                "explanation": row["explanation"],
                "source": row["source_name"],
                "source_url": row["source_url"],
            }
        )

    for model, payload in by_model.items():
        claims = payload["claims"]
        total = len(claims)
        correct = sum(1 for claim in claims if claim["verdict"] == "verificado")
        false = sum(1 for claim in claims if claim["verdict"] == "refutado")
        payload["score"] = {
            "total_claims": total,
            "accuracy_pct": round((correct / total) * 100, 2) if total else 0.0,
            "hallucination_pct": round((false / total) * 100, 2) if total else 0.0,
        }

    report = {
        "question_id": question_id,
        "question": question,
        "models": by_model,
    }
    path = report_dir / f"question_{question_id}.json"
    path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    return path


def print_question_table(rows: list[dict[str, Any]]) -> None:
    table = [
        [
            row["model_name"],
            row["run_index"],
            row["period"] or "-",
            row["metric"] or "-",
            row["value"] if row["value"] is not None else "-",
            row["verdict"],
            row["explanation"],
        ]
        for row in rows
    ]
    print(tabulate(table, headers=["Modelo", "Run", "Periodo", "Metrica", "Valor", "Veredicto", "Explicacion"]))
