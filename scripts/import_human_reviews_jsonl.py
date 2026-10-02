#!/usr/bin/env python3
"""Espeja data/human_reviews.jsonl en PostgreSQL (iae_human_reviews_jsonl).

No interpreta ni mapea el veredicto humano: copia cada linea tal cual, con
su numero de linea, y resuelve claim_id por (report_id, model_name,
claim_index). Reejecutable: las lineas ya cargadas no se duplican.
Ver CHANGELOG 2026-10-02.

Uso: python3 scripts/import_human_reviews_jsonl.py [--dry-run]
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from scripts.import_reports_to_postgres import json_literal, sql_literal  # noqa: E402

JSONL = ROOT / "data" / "human_reviews.jsonl"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    statements = ["begin;"]
    total = 0
    for line_no, line in enumerate(JSONL.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        try:
            entry = json.loads(line)
        except json.JSONDecodeError:
            continue
        report_id = entry.get("report_id")
        claim_key = entry.get("claim_key") or ""
        if not report_id or ":" not in claim_key:
            continue
        model_name, _, idx = claim_key.rpartition(":")
        claim_index = int(idx) if idx.isdigit() else None
        total += 1
        statements.append(
            "insert into iae_human_reviews_jsonl(line_no, report_id, claim_key, model_name, claim_index, claim_id, serie, "
            "claim_text, veredicto_humano, tipo_error, comentario, revisor, source_file, review_batch, reviewed_at, raw) "
            "select " + ", ".join([
                str(line_no),
                sql_literal(report_id),
                sql_literal(claim_key),
                sql_literal(model_name or None),
                sql_literal(claim_index),
                f"(select id from iae_model_claims where report_id = {sql_literal(report_id)} and model_name = {sql_literal(model_name)} and claim_index = {sql_literal(claim_index)})",
                f"(select serie from iae_reports where report_id = {sql_literal(report_id)})",
                sql_literal(entry.get("claim_text")),
                sql_literal(entry.get("veredicto_humano") or "sin_clasificar"),
                sql_literal(entry.get("tipo_error")),
                sql_literal(entry.get("comentario")),
                sql_literal(entry.get("revisor") or entry.get("reviewer")),
                sql_literal(entry.get("source_file") or entry.get("review_source")),
                sql_literal(entry.get("review_batch")),
                sql_literal(entry.get("imported_at") or entry.get("created_at")),
                json_literal(entry),
            ])
            + " on conflict (report_id, claim_key, line_no) do nothing;"
        )
    statements.append("commit;")
    sql = "\n".join(statements) + "\n"
    print(f"lineas a espejar: {total}")
    if args.dry_run:
        return 0
    done = subprocess.run(
        ["runuser", "-u", "postgres", "--", "psql", "-d", "ia_evidencia", "-v", "ON_ERROR_STOP=1", "-q"],
        input=sql, text=True, capture_output=True, cwd="/tmp",
    )
    if done.returncode != 0:
        sys.stderr.write(done.stderr)
        return done.returncode
    print("espejado.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
