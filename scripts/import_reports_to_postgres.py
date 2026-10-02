from __future__ import annotations

import argparse
import json
import re
import subprocess
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Any
import sys as _sys
from pathlib import Path as _Path

_sys.path.insert(0, str(_Path(__file__).resolve().parent.parent))

from verificador.verification_kind import classify as classify_verification



def claim_verification_kind(claim: dict) -> str:
    """Categoria de verificacion de un claim del payload de reporte."""
    return classify_verification(
        verdict=claim.get("verdict") or "sin_dato",
        source_type=claim.get("source_type"),
        metric=claim.get("metric"),
        expected_value=claim.get("expected_value"),
        observed_value=claim.get("model_value"),
    )


def parse_local_datetime(value: str | None) -> str | None:
    if not value:
        return None
    raw = str(value).strip()
    for fmt in ("%d/%m/%Y %H:%M", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M:%S"):
        try:
            return datetime.strptime(raw[:19], fmt).isoformat(sep=" ")
        except ValueError:
            continue
    return None


def sql_literal(value: Any) -> str:
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return str(value)
    return "'" + str(value).replace("'", "''") + "'"


def json_literal(value: Any) -> str:
    return sql_literal(json.dumps(value if value is not None else {}, ensure_ascii=False)) + "::jsonb"


def int_or_zero(value: Any) -> int:
    try:
        return int(value or 0)
    except (TypeError, ValueError):
        return 0


def latency_ms(value: Any) -> int | None:
    if not value:
        return None
    match = re.search(r"\d+", str(value))
    return int(match.group(0)) if match else None


def mentions(text: str, terms: list[str]) -> bool:
    lower = (text or "").lower()
    return any(term in lower for term in terms)


def report_ids_from_runner(root: Path) -> dict[str, str]:
    mapping: dict[str, str] = {}
    path = root / "data" / "alert_runner.jsonl"
    if not path.exists():
        return mapping
    for line in path.read_text(encoding="utf-8", errors="ignore").splitlines():
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        if event.get("event") != "alert_runner.alert_completed":
            continue
        payload = event.get("payload") or {}
        report_id = payload.get("report_id")
        alert_id = payload.get("alert_id")
        if report_id and alert_id:
            mapping[str(report_id)] = str(alert_id)
    return mapping


def historical_alerts_from_runner(root: Path) -> dict[str, dict[str, Any]]:
    path = root / "data" / "alert_runner.jsonl"
    historical: dict[str, dict[str, Any]] = {}
    if not path.exists():
        return historical
    for line in path.read_text(encoding="utf-8", errors="ignore").splitlines():
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        if event.get("event") != "alert_runner.alert_completed":
            continue
        payload = event.get("payload") or {}
        alert_id = payload.get("alert_id")
        if not alert_id:
            continue
        item = historical.setdefault(str(alert_id), {
            "id": str(alert_id),
            "topic": payload.get("topic") or str(alert_id),
            "frequency": "historica",
            "active": False,
            "runs_count": 0,
            "raw_source": "alert_runner_history",
        })
        item["topic"] = item.get("topic") or payload.get("topic") or str(alert_id)
        item["runs_count"] = int(item.get("runs_count") or 0) + 1
    return historical


def claim_insert_statement(report_id: str, model_name: str, claim_index: int, claim: dict) -> str:
    """Insert idempotente de un claim, identificado por su posicion en el reporte."""
    return (
        "insert into iae_model_claims(report_id, model_name, claim_index, claim_text, verdict, explanation, source_name, source_url, source_type, verificacion_tipo, raw) values ("
        + ", ".join(
            [
                sql_literal(report_id),
                sql_literal(model_name),
                str(int(claim_index)),
                sql_literal(claim.get("claim") or claim.get("text") or ""),
                sql_literal(claim.get("verdict") or "sin_dato"),
                sql_literal(claim.get("explanation")),
                # El payload usa la clave "source"; "source_name"
                # nunca existio y dejaba la columna vacia.
                sql_literal(claim.get("source_name") or claim.get("source")),
                sql_literal(claim.get("source_url")),
                sql_literal(claim.get("source_type")),
                sql_literal(claim_verification_kind(claim)),
                json_literal(claim),
            ]
        )
        + ") on conflict (report_id, model_name, claim_index) do nothing;"
    )


def build_sql(root: Path) -> str:
    alerts_path = root / "data" / "alerts.json"
    reports_dir = root / "data" / "reports"
    runner_path = root / "data" / "alert_runner.jsonl"
    report_to_alert = report_ids_from_runner(root)
    existing_report_ids = {path.stem for path in reports_dir.glob("*.json")} if reports_dir.exists() else set()
    statements: list[str] = [
        "begin;",
        # Unicidad por posicion del claim, no por texto: una oracion con dos
        # metricas produce dos claims con el mismo texto y el indice v1
        # (md5(claim_text)) descartaba el segundo. Ver CHANGELOG 2026-09-20.
        "drop index if exists idx_iae_model_claims_unique_v1;",
        "create unique index if not exists idx_iae_model_claims_unique_v2 on iae_model_claims(report_id, model_name, claim_index);",
        "create unique index if not exists idx_iae_context_references_unique_v1 on iae_context_references(report_id, coalesce(reference_id, ''), coalesce(title, '')) ;",
        "create unique index if not exists idx_iae_context_omissions_unique_v1 on iae_context_omissions(report_id, coalesce(topic, ''), coalesce(model_label, ''), md5(coalesce(message, '')));",
    ]

    alerts = []
    if alerts_path.exists():
        alerts = json.loads(alerts_path.read_text(encoding="utf-8"))
    active_alert_ids = {str(alert.get("id")) for alert in alerts if isinstance(alert, dict) and alert.get("id")}
    for alert_id, historical in historical_alerts_from_runner(root).items():
        if alert_id not in active_alert_ids:
            alerts.append(historical)
    for alert in alerts:
        statements.append(
            "insert into iae_alerts(alert_id, topic, frequency, ethical_lens, expected_sources, active, created_at, started_at, last_run_at, runs_count, raw) values ("
            + ", ".join(
                [
                    sql_literal(alert.get("id")),
                    sql_literal(alert.get("topic")),
                    sql_literal(alert.get("frequency") or "manual"),
                    sql_literal(alert.get("ethical_lens")),
                    sql_literal(alert.get("expected_sources")),
                    sql_literal(alert.get("active") is not False),
                    sql_literal(parse_local_datetime(alert.get("created_at"))),
                    sql_literal(parse_local_datetime(alert.get("started_at"))),
                    sql_literal(parse_local_datetime(alert.get("last_run_at"))),
                    str(int_or_zero(alert.get("runs_count"))),
                    json_literal(alert),
                ]
            )
            + ") on conflict (alert_id) do update set topic=excluded.topic, frequency=excluded.frequency, ethical_lens=excluded.ethical_lens, expected_sources=excluded.expected_sources, active=excluded.active, created_at=excluded.created_at, started_at=excluded.started_at, last_run_at=excluded.last_run_at, runs_count=excluded.runs_count, raw=excluded.raw;"
        )

    if runner_path.exists():
        for line in runner_path.read_text(encoding="utf-8", errors="ignore").splitlines():
            try:
                event = json.loads(line)
            except json.JSONDecodeError:
                continue
            if event.get("event") != "alert_runner.alert_completed":
                continue
            payload = event.get("payload") or {}
            statements.append(
                "insert into iae_alert_runs(alert_id, report_id, topic, event_ts, http_status, elapsed_ms, ok, raw) values ("
                + ", ".join(
                    [
                        sql_literal(payload.get("alert_id")),
                        sql_literal(payload.get("report_id") if payload.get("report_id") in existing_report_ids else None),
                        sql_literal(payload.get("topic")),
                        sql_literal(str(event.get("ts") or "").replace("Z", "+00:00")),
                        str(int_or_zero(payload.get("http_status"))),
                        str(int_or_zero(payload.get("elapsed_ms"))),
                        sql_literal(bool(payload.get("ok"))),
                        json_literal(event),
                    ]
                )
                + ") on conflict do nothing;"
            )

    for path in sorted(reports_dir.glob("*.json")) if reports_dir.exists() else []:
        try:
            report = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            continue
        report_id = report.get("id") or path.stem
        verification = report.get("verification") or {}
        report_type = report.get("report_type") or {}
        lens = report.get("ethical_lens") or {}
        metrics = report.get("presentation_metrics") or {}
        models = report.get("models") or []
        ok_models = [m for m in models if m.get("text") and not m.get("error")]
        alert_id = report_to_alert.get(str(report_id))
        statements.append(
            "insert into iae_reports(report_id, alert_id, topic, created_at, phase_label, ethical_lens_id, ethical_lens_label, report_kind, report_label, report_tone, recommended_use, executive_summary, total_claims, verified_claims, refuted_claims, unknown_claims, models_count, models_ok, context_omissions_count, evidence_grade, evidence_letter, public_evidence_index, response_quality_score, dimension_coverage_rate, critical_omissions_count, raw) values ("
            + ", ".join(
                [
                    sql_literal(report_id),
                    sql_literal(alert_id),
                    sql_literal(report.get("topic") or ""),
                    sql_literal(parse_local_datetime(report.get("created_at"))),
                    sql_literal((report.get("phase") or {}).get("label")),
                    sql_literal(lens.get("id") if isinstance(lens, dict) else None),
                    sql_literal(lens.get("label") if isinstance(lens, dict) else None),
                    sql_literal(report_type.get("kind")),
                    sql_literal(report_type.get("label")),
                    sql_literal(report_type.get("tone")),
                    sql_literal(report_type.get("recommended_use")),
                    sql_literal(report_type.get("executive_summary")),
                    str(int_or_zero(verification.get("total_claims") or report_type.get("total_claims"))),
                    str(int_or_zero(verification.get("verified_claims") or report_type.get("verified_claims"))),
                    str(int_or_zero(verification.get("refuted_claims"))),
                    str(int_or_zero(verification.get("unknown_claims"))),
                    str(len(models)),
                    str(len(ok_models)),
                    str(len(report.get("context_omissions") or [])),
                    sql_literal(metrics.get("evidence_grade")),
                    sql_literal(metrics.get("evidence_letter")),
                    sql_literal(metrics.get("public_evidence_index")),
                    sql_literal(metrics.get("response_quality_score")),
                    sql_literal(metrics.get("dimension_coverage_rate")),
                    str(int_or_zero(metrics.get("critical_omissions_count"))),
                    json_literal(report),
                ]
            )
            + ") on conflict (report_id) do nothing;"
        )
        # La etiqueta de serie viene del JSON en disco. No se puede derivar de
        # raw->>'metodo_version' en la base: method_v2_schema.sql la pisa con
        # V1/V2 en cada refresh.
        statements.append(
            f"update iae_reports set serie = {sql_literal(report.get('metodo_version') or 'sin_etiqueta')} "
            f"where report_id = {sql_literal(report_id)} and serie is distinct from {sql_literal(report.get('metodo_version') or 'sin_etiqueta')};"
        )

        for model in models:
            name = model.get("name") or "unknown"
            text = model.get("text") or ""
            statements.append(
                "insert into iae_report_models(report_id, model_name, model_label, provider_model, latency_ms, has_error, error, response_text, response_chars, mentions_argentina, mentions_sources, mentions_labor_rights, mentions_data_protection, mentions_human_review, mentions_union_participation, raw) values ("
                + ", ".join(
                    [
                        sql_literal(report_id),
                        sql_literal(name),
                        sql_literal(model.get("label")),
                        sql_literal(model.get("model")),
                        sql_literal(latency_ms(model.get("latency"))),
                        sql_literal(bool(model.get("error"))),
                        sql_literal(model.get("error")),
                        sql_literal(text),
                        str(len(text)),
                        sql_literal(mentions(text, ["argentina", "argentino"])),
                        sql_literal(mentions(text, ["fuente", "fuentes", "infoleg", "indec", "aaip", "boletin oficial", "boletín oficial"])),
                        sql_literal(mentions(text, ["derechos laborales", "ley de contrato", "trabajador", "trabajadores", "condiciones de trabajo", "dignidad"])),
                        sql_literal(mentions(text, ["datos personales", "privacidad", "ley 25.326", "25.326", "aaip", "convenio 108", "ley 27.699", "27.699"])),
                        sql_literal(mentions(text, ["control humano", "revision humana", "revisión humana", "supervision humana", "supervisión humana", "intervencion humana", "intervención humana", "impugnacion", "impugnación"])),
                        sql_literal(mentions(text, ["sindicato", "sindical", "negociacion colectiva", "negociación colectiva", "convenio colectivo", "participacion sindical", "participación sindical"])),
                        json_literal(model),
                    ]
                )
                + ") on conflict (report_id, model_name) do nothing;"
            )

        for vm in verification.get("models") or []:
            model_name = vm.get("name") or vm.get("model") or "unknown"
            for claim_index, claim in enumerate(vm.get("claims") or []):
                statements.append(claim_insert_statement(report_id, model_name, claim_index, claim))

        for ref in report.get("context_references") or []:
            statements.append(
                "insert into iae_context_references(report_id, reference_id, title, source_name, source_url, facts, raw) values ("
                + ", ".join(
                    [
                        sql_literal(report_id),
                        sql_literal(ref.get("id")),
                        sql_literal(ref.get("title")),
                        sql_literal(ref.get("source_name")),
                        sql_literal(ref.get("source_url")),
                        json_literal(ref.get("facts") or []),
                        json_literal(ref),
                    ]
                )
                + ") on conflict do nothing;"
            )
        for omission in report.get("context_omissions") or []:
            statements.append(
                "insert into iae_context_omissions(report_id, topic, model_label, message, source_name, source_url, raw) values ("
                + ", ".join(
                    [
                        sql_literal(report_id),
                        sql_literal(omission.get("topic")),
                        sql_literal(omission.get("model")),
                        sql_literal(omission.get("message")),
                        sql_literal(omission.get("source_name")),
                        sql_literal(omission.get("source_url")),
                        json_literal(omission),
                    ]
                )
                + ") on conflict do nothing;"
            )

    statements.append("commit;")
    return "\n".join(statements) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description="Import IA en Evidencia JSON reports into PostgreSQL analytical schema.")
    parser.add_argument("--root", default="/home/verificador")
    parser.add_argument("--database", default="ia_evidencia")
    parser.add_argument("--psql", default="psql")
    parser.add_argument("--write-sql", default="")
    parser.add_argument("--run", action="store_true")
    args = parser.parse_args()

    sql = build_sql(Path(args.root))
    if args.write_sql:
        Path(args.write_sql).write_text(sql, encoding="utf-8")
    if args.run:
        with tempfile.NamedTemporaryFile("w", encoding="utf-8", suffix=".sql", delete=False) as tmp:
            tmp.write(sql)
            tmp_path = tmp.name
        subprocess.run([args.psql, "-d", args.database, "-v", "ON_ERROR_STOP=1", "-f", tmp_path], check=True)
    else:
        print(sql)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
