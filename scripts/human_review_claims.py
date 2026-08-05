#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import subprocess
import sys
from pathlib import Path
from typing import Iterable

ALLOWED_VERDICTS = {"verificado", "refutado", "sin_dato", "orientativo"}
DEFAULT_OUTPUT = Path("/home/verificador/data/human_review_queue.csv")


def sql_literal(value: str | None) -> str:
    if value is None or value == "":
        return "null"
    return "'" + value.replace("'", "''") + "'"


def run_psql(sql: str, *, copy: bool = False) -> str:
    cmd = ["runuser", "-u", "postgres", "--", "psql", "-d", "ia_evidencia", "-v", "ON_ERROR_STOP=1"]
    if copy:
        cmd.extend(["-A", "-F", ",", "-q", "-c", sql])
        data = None
    else:
        cmd.extend(["-P", "pager=off", "-c", sql])
        data = None
    proc = subprocess.run(cmd, input=data, text=True, capture_output=True)
    if proc.returncode != 0:
        sys.stderr.write(proc.stderr)
        raise SystemExit(proc.returncode)
    if proc.stderr:
        sys.stderr.write(proc.stderr)
    return proc.stdout


def export_queue(args: argparse.Namespace) -> None:
    output = Path(args.output or DEFAULT_OUTPUT)
    output.parent.mkdir(parents=True, exist_ok=True)
    reason_filter = ""
    if args.only_changes:
        reason_filter = "and coalesce(mc.cambio, '') <> 'igual'"
    sql = f"""
copy (
    select
        mc.id as claim_id,
        mc.report_id,
        r.created_at,
        r.topic,
        mc.model_name,
        mc.verdict as verdict_v1,
        mc.veredicto_v2,
        mc.cambio,
        mc.motivo_cambio,
        mc.claim_text,
        mc.source_name,
        mc.source_url,
        ''::text as nuevo_veredicto_v2,
        ''::text as nuevo_motivo_cambio,
        ''::text as reviewer,
        ''::text as nueva_fuente_nombre,
        ''::text as nueva_fuente_url,
        ''::text as nota_evidencia
    from iae_model_claims mc
    join iae_reports r on r.report_id = mc.report_id
    where 1=1 {reason_filter}
    order by
        case when mc.veredicto_v2 = 'sin_dato' then 0 else 1 end,
        r.created_at desc,
        mc.id
    limit {int(args.limit)}
) to stdout with csv header
"""
    cmd = ["runuser", "-u", "postgres", "--", "psql", "-d", "ia_evidencia", "-v", "ON_ERROR_STOP=1", "-q", "-c", sql]
    proc = subprocess.run(cmd, text=True, capture_output=True)
    if proc.returncode != 0:
        sys.stderr.write(proc.stderr)
        raise SystemExit(proc.returncode)
    output.write_text(proc.stdout, encoding="utf-8")
    print(f"Cola exportada: {output}")


def apply_reviews(args: argparse.Namespace) -> None:
    input_path = Path(args.input)
    if not input_path.exists():
        raise SystemExit(f"No existe el CSV: {input_path}")
    applied = 0
    skipped = 0
    with input_path.open("r", encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        for row in reader:
            claim_id = (row.get("claim_id") or "").strip()
            verdict = (row.get("nuevo_veredicto_v2") or row.get("veredicto_v2") or "").strip()
            reason = (row.get("nuevo_motivo_cambio") or row.get("motivo_cambio") or "").strip()
            reviewer = (row.get("reviewer") or args.reviewer or "controlador_humano").strip()
            source_name = (row.get("nueva_fuente_nombre") or row.get("source_name") or "").strip()
            source_url = (row.get("nueva_fuente_url") or row.get("source_url") or "").strip()
            evidence_note = (row.get("nota_evidencia") or "").strip()
            if not claim_id or not verdict:
                skipped += 1
                continue
            if verdict not in ALLOWED_VERDICTS:
                raise SystemExit(f"Veredicto invalido en claim {claim_id}: {verdict}")
            if not reason:
                raise SystemExit(f"Falta nuevo_motivo_cambio en claim {claim_id}")
            sql = "select * from iae_apply_human_review({claim_id}, {verdict}, {reason}, {reviewer}, {source_name}, {source_url}, {evidence_note});".format(
                claim_id=int(claim_id),
                verdict=sql_literal(verdict),
                reason=sql_literal(reason),
                reviewer=sql_literal(reviewer),
                source_name=sql_literal(source_name),
                source_url=sql_literal(source_url),
                evidence_note=sql_literal(evidence_note),
            )
            run_psql(sql)
            applied += 1
    print(f"Revisiones aplicadas: {applied}. Filas omitidas: {skipped}.")


def status(_: argparse.Namespace) -> None:
    sql = """
select 'claims_v2' as bloque, veredicto_v2 as estado, count(*) from iae_model_claims group by veredicto_v2
union all
select 'cambios' as bloque, cambio as estado, count(*) from iae_model_claims group by cambio
union all
select 'revisiones_humanas' as bloque, review_status as estado, count(*) from iae_human_claim_reviews group by review_status
order by bloque, estado;
"""
    print(run_psql(sql))
    print(run_psql("select * from iae_v_presentation_summary_v1_v2;"))


def main(argv: Iterable[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Control humano de veredictos V2 para IA en Evidencia")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_export = sub.add_parser("export", help="Exporta una cola CSV de claims para revision humana")
    p_export.add_argument("--limit", type=int, default=200)
    p_export.add_argument("--output", default=str(DEFAULT_OUTPUT))
    p_export.add_argument("--only-changes", action="store_true")
    p_export.set_defaults(func=export_queue)

    p_apply = sub.add_parser("apply", help="Aplica revisiones humanas desde CSV")
    p_apply.add_argument("--input", required=True)
    p_apply.add_argument("--reviewer", default="controlador_humano")
    p_apply.set_defaults(func=apply_reviews)

    p_status = sub.add_parser("status", help="Muestra estado V2 y revisiones humanas")
    p_status.set_defaults(func=status)

    args = parser.parse_args(list(argv) if argv is not None else None)
    args.func(args)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
