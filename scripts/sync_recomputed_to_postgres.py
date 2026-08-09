#!/usr/bin/env python3
"""Sincroniza Postgres con los reportes recomputados, por UPDATE en su lugar.

No borra ni reinserta: `iae_alert_runs` (522 filas) y los snapshots diarios
referencian `iae_reports`, y un delete+insert destruiria ese registro historico.
El texto de los claims no cambio, solo su lectura, asi que cada fila se puede
localizar por (report_id, model_name, md5(claim_text)) -- el mismo indice unico
que usa el importador.

Emite SQL a stdout. Aplicar con:
    psql -d ia_evidencia -v ON_ERROR_STOP=1 -f <archivo>
"""
from __future__ import annotations

import glob
import hashlib
import json
import sys
from pathlib import Path

REPORTS = Path("/home/verificador/data/reports")


def lit(value) -> str:
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return repr(value)
    return "'" + str(value).replace("'", "''") + "'"


def jlit(value) -> str:
    return lit(json.dumps(value, ensure_ascii=False)) + "::jsonb"


def main() -> int:
    out: list[str] = ["begin;"]
    n_claims = n_reports = 0

    for path in sorted(REPORTS.glob("*.json")):
        d = json.loads(path.read_text(encoding="utf-8"))
        rid = d.get("id")
        if not rid:
            continue
        ver = d.get("verification") or {}
        pm = d.get("presentation_metrics") or {}

        out.append(
            "update iae_reports set "
            f"total_claims = {int(ver.get('total_claims') or 0)}, "
            f"verified_claims = {int(ver.get('verified_claims') or 0)}, "
            f"refuted_claims = {int(ver.get('refuted_claims') or 0)}, "
            f"unknown_claims = {int(ver.get('unknown_claims') or 0)}, "
            f"evidence_grade = {lit(pm.get('evidence_grade'))}, "
            f"evidence_letter = {lit(pm.get('evidence_letter'))}, "
            f"public_evidence_index = {lit(pm.get('public_evidence_index'))} "
            f"where report_id = {lit(rid)};"
        )
        n_reports += 1

        for model in ver.get("models") or []:
            name = model.get("name") or ""
            for claim in model.get("claims") or []:
                text = claim.get("claim") or ""
                digest = hashlib.md5(text.encode("utf-8")).hexdigest()
                out.append(
                    "update iae_model_claims set "
                    f"verdict = {lit(claim.get('verdict'))}, "
                    f"explanation = {lit(claim.get('explanation'))}, "
                    f"source_name = {lit(claim.get('source'))}, "
                    f"source_url = {lit(claim.get('source_url'))}, "
                    f"source_type = {lit(claim.get('source_type'))}, "
                    f"verificacion_tipo = {lit(claim.get('verificacion_tipo'))}, "
                    f"raw = {jlit(claim)} "
                    f"where report_id = {lit(rid)} and model_name = {lit(name)} "
                    f"and md5(claim_text) = {lit(digest)};"
                )
                n_claims += 1

    out.append("commit;")
    print("\n".join(out))
    print(f"-- reportes: {n_reports} | claims: {n_claims}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
