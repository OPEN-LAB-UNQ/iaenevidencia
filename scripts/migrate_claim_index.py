"""Migracion unica (2026-09-20): indice unico de claims por posicion, no por texto.

Problema: idx_iae_model_claims_unique_v1 usaba (report_id, model_name,
md5(claim_text)). Una oracion con dos metricas produce dos claims con el
mismo texto (p. ej. "actividad 48,4% y empleo 45,3%"); PostgreSQL guardaba
solo el primero. Ver CHANGELOG 2026-09-20.

Que hace:
  1. agrega iae_model_claims.claim_index y lo completa para las filas
     existentes SIN cambiar su id (iae_human_claim_reviews.claim_id las
     referencia);
  2. inserta los claims que faltaban;
  3. reemplaza el indice unico v1 por (report_id, model_name, claim_index);
  4. marca los reportes apartados en el reset de V4 (16/08/2026) con
     estado_archivo = 'descartado_reset_v4'. No borra nada.

Por defecto corre en seco: imprime el resumen y no toca la base.
Uso: python3 scripts/migrate_claim_index.py [--apply]
"""
from __future__ import annotations

import argparse
import collections
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from scripts.import_reports_to_postgres import claim_insert_statement, sql_literal  # noqa: E402

DB = "ia_evidencia"
RESET_V4_DIRS = sorted((ROOT / "backups").glob("v4_reset_*_20260816_*"))


def psql(sql: str, *, tuples: bool = False) -> str:
    cmd = ["runuser", "-u", "postgres", "--", "psql", "-d", DB, "-v", "ON_ERROR_STOP=1", "-q"]
    if tuples:
        cmd += ["-t", "-A"]
    done = subprocess.run(cmd, input=sql, text=True, capture_output=True, cwd="/tmp")
    if done.returncode != 0:
        raise SystemExit("psql fallo:\n" + done.stderr)
    return done.stdout


def load_reports() -> tuple[dict[str, dict], set[str]]:
    reports: dict[str, dict] = {}
    for path in (ROOT / "data" / "reports").glob("*.json"):
        report = json.loads(path.read_text(encoding="utf-8"))
        reports[report.get("id") or path.stem] = report
    discarded: set[str] = set()
    for folder in RESET_V4_DIRS:
        for path in folder.glob("*.json"):
            report = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(report, dict) or "models" not in report:
                continue
            rid = report.get("id") or path.stem
            if rid in reports:
                continue
            reports[rid] = report
            discarded.add(rid)
    return reports, discarded


def claim_text(claim: dict) -> str:
    return claim.get("claim") or claim.get("text") or ""


def fingerprint(text: str, raw: dict) -> tuple:
    return (text, str(raw.get("metric")), str(raw.get("model_value")))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()

    reports, discarded = load_reports()
    rows = json.loads(
        psql(
            "select coalesce(json_agg(json_build_object('id', id, 'r', report_id, 'm', model_name, "
            "'t', claim_text, 'raw', raw) order by id), '[]'::json) from iae_model_claims;",
            tuples=True,
        )
    )
    existing: dict[tuple[str, str], list[dict]] = collections.defaultdict(list)
    for row in rows:
        existing[(row["r"], row["m"])].append(row)

    updates: list[tuple[int, int]] = []
    inserts: list[str] = []
    inserted_by_version: collections.Counter = collections.Counter()
    unmatched_rows = 0
    pg_reports = {row["r"] for row in rows}

    for rid, report in reports.items():
        for vm in (report.get("verification") or {}).get("models") or []:
            name = vm.get("name") or vm.get("model") or "unknown"
            claims = vm.get("claims") or []
            pending = list(existing.get((rid, name), []))
            assigned: dict[int, dict] = {}
            # Pasada 1: coincidencia exacta texto + metrica + valor.
            for idx, claim in enumerate(claims):
                fp = fingerprint(claim_text(claim), claim)
                for row in pending:
                    if fingerprint(row["t"], row["raw"] or {}) == fp:
                        assigned[idx] = row
                        pending.remove(row)
                        break
            # Pasada 2: solo por texto, primer indice libre.
            for idx, claim in enumerate(claims):
                if idx in assigned:
                    continue
                for row in pending:
                    if row["t"] == claim_text(claim):
                        assigned[idx] = row
                        pending.remove(row)
                        break
            unmatched_rows += len(pending)
            for idx, claim in enumerate(claims):
                if idx in assigned:
                    updates.append((assigned[idx]["id"], idx))
                elif rid in pg_reports:
                    inserts.append(claim_insert_statement(rid, name, idx, claim))
                    inserted_by_version[report.get("metodo_version") or "sin_etiqueta"] += 1

    orphan_reports = pg_reports - set(reports)
    print(f"filas existentes en PostgreSQL : {len(rows)}")
    print(f"  con claim_index asignable    : {len(updates)}")
    print(f"  sin correspondencia en JSON  : {unmatched_rows}")
    print(f"claims faltantes a insertar    : {len(inserts)}  {dict(inserted_by_version)}")
    print(f"reportes PG sin JSON           : {len(orphan_reports)}")
    print(f"reportes a marcar descartados  : {len(discarded & pg_reports)}")
    if unmatched_rows or orphan_reports or len(updates) != len(rows):
        raise SystemExit("ABORTA: hay filas sin correspondencia; no se toca la base.")
    if not args.apply:
        print("(en seco: no se modifico nada; usar --apply)")
        return 0

    sql = ["begin;"]
    sql.append("alter table iae_model_claims add column if not exists claim_index integer;")
    sql.append("alter table iae_reports add column if not exists estado_archivo text;")
    sql.append("alter table iae_reports add column if not exists estado_archivo_nota text;")
    sql.append("create temp table _ci(id bigint primary key, idx integer) on commit drop;")
    for start in range(0, len(updates), 500):
        chunk = ", ".join(f"({i}, {x})" for i, x in updates[start:start + 500])
        sql.append(f"insert into _ci values {chunk};")
    sql.append("update iae_model_claims mc set claim_index = _ci.idx from _ci where _ci.id = mc.id;")
    sql.append("drop index if exists idx_iae_model_claims_unique_v1;")
    sql.append(
        "create unique index if not exists idx_iae_model_claims_unique_v2 "
        "on iae_model_claims(report_id, model_name, claim_index);"
    )
    sql.extend(inserts)
    sql.append("alter table iae_model_claims alter column claim_index set not null;")
    if discarded:
        ids = ", ".join(sql_literal(r) for r in sorted(discarded))
        sql.append(
            "update iae_reports set estado_archivo = 'descartado_reset_v4', estado_archivo_nota = "
            + sql_literal(
                "Apartado el 16/08/2026 en el reset de V4 (JSON en backups/v4_reset_*). "
                "No integra ninguna serie. Ver CHANGELOG 2026-09-20."
            )
            + f" where report_id in ({ids});"
        )
    sql.append("commit;")
    psql("\n".join(sql) + "\n")
    print("aplicado.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
