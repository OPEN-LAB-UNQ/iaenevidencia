#!/usr/bin/env python3
"""Backfill de verificacion_tipo y source_type sobre filas historicas.

Lee el jsonb `raw` de cada claim ya cargado (que conserva source_type,
metric, expected_value y model_value), lo pasa por el mismo clasificador
que usa el importador, y emite los UPDATE correspondientes.

No modifica verdict ni veredicto_v2. Reejecutable.

Uso:
    python scripts/backfill_verification_kind.py            # emite SQL a stdout
    python scripts/backfill_verification_kind.py --apply    # lo aplica via psql
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from verificador.verification_kind import classify  # noqa: E402

DB = "ia_evidencia"
SELECT = "select id, verdict, raw::text from iae_model_claims"


def psql(sql: str, capture: bool = True) -> str:
    cmd = ["runuser", "-u", "postgres", "--", "psql", "-d", DB, "-t", "-A", "-F", "\t", "-c", sql]
    out = subprocess.run(cmd, capture_output=capture, text=True, check=True)
    return out.stdout if capture else ""


def sql_str(value: str | None) -> str:
    if value is None:
        return "null"
    return "'" + value.replace("'", "''") + "'"


def to_float(value) -> float | None:
    if value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()

    rows = [ln for ln in psql(SELECT).splitlines() if ln.strip()]
    updates: list[str] = []
    tally: dict[str, int] = {}

    for line in rows:
        parts = line.split("\t", 2)
        if len(parts) != 3:
            continue
        claim_id, verdict, raw_text = parts
        try:
            raw = json.loads(raw_text)
        except json.JSONDecodeError:
            raw = {}

        kind = classify(
            verdict=verdict,
            source_type=raw.get("source_type") or None,
            metric=raw.get("metric") or None,
            expected_value=to_float(raw.get("expected_value")),
            observed_value=to_float(raw.get("model_value")),
        )
        tally[kind] = tally.get(kind, 0) + 1

        updates.append(
            f"update iae_model_claims set verificacion_tipo = {sql_str(kind)}, "
            f"source_type = {sql_str(raw.get('source_type') or None)} "
            f"where id = {int(claim_id)};"
        )

    print(f"-- filas: {len(updates)}", file=sys.stderr)
    for kind, count in sorted(tally.items(), key=lambda kv: -kv[1]):
        print(f"--   {kind}: {count}", file=sys.stderr)

    script = "begin;\n" + "\n".join(updates) + "\ncommit;\n"

    if not args.apply:
        print(script)
        print("-- (dry-run: usar --apply para ejecutar)", file=sys.stderr)
        return 0

    proc = subprocess.run(
        ["runuser", "-u", "postgres", "--", "psql", "-d", DB, "-v", "ON_ERROR_STOP=1", "-q"],
        input=script,
        text=True,
        capture_output=True,
    )
    if proc.returncode != 0:
        print(proc.stderr, file=sys.stderr)
        return 1
    print("-- aplicado", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
