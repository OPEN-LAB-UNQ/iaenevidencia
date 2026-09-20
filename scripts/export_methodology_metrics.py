#!/usr/bin/env python3
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

OUTPUT = Path("/home/verificador/data/methodology_metrics.json")
PUBLISHED_SNAPSHOT = OUTPUT.parent / "methodology_metrics.publicado_20260827.json"

SQL = r"""
with claim_level as (
    select
        count(mc.*)::int as total_claims,
        count(mc.*) filter (where mc.verdict = 'verificado')::int as verified_claims,
        count(mc.*) filter (where mc.verdict = 'refutado')::int as refuted_claims,
        count(mc.*) filter (where coalesce(mc.verdict, 'sin_dato') in ('sin_dato', 'orientativo'))::int as unknown_claims,
        count(mc.*) filter (where mc.veredicto_v2 = 'verificado')::int as verified_claims_v2,
        count(mc.*) filter (where mc.veredicto_v2 = 'refutado')::int as refuted_claims_v2,
        count(mc.*) filter (where coalesce(mc.veredicto_v2, 'sin_dato') in ('sin_dato', 'orientativo'))::int as unknown_claims_v2
    from iae_model_claims mc
    join iae_reports r on r.report_id = mc.report_id
    where r.created_at < timestamp '2026-08-04 00:00:00'
), report_level as (
    select
        count(*)::int as reports,
        count(distinct alert_id) filter (where alert_id is not null)::int as alerts,
        coalesce(sum(total_claims), 0)::int as total_claims,
        coalesce(sum(verified_claims), 0)::int as verified_claims,
        coalesce(sum(refuted_claims), 0)::int as refuted_claims,
        coalesce(sum(unknown_claims), 0)::int as unknown_claims,
        coalesce(sum(total_claims_v2), 0)::int as total_claims_v2,
        coalesce(sum(verified_claims_v2), 0)::int as verified_claims_v2,
        coalesce(sum(refuted_claims_v2), 0)::int as refuted_claims_v2,
        coalesce(sum(unknown_claims_v2), 0)::int as unknown_claims_v2
    from iae_reports
    where created_at < timestamp '2026-08-04 00:00:00'
), inventory as (
    select
        count(*)::int as reports,
        coalesce(sum(total_claims), 0)::int as total_claims
    from iae_reports
), discrepancies as (
    select coalesce(jsonb_agg(jsonb_build_object(
        'report_id', report_id,
        'created_at', created_at,
        'topic', topic,
        'report_verified_v1', report_verified_v1,
        'claim_verified_v1', claim_verified_v1,
        'claim_verified_v2', claim_verified_v2,
        'delta_report_vs_claims', delta_report_vs_claims
    ) order by abs(delta_report_vs_claims) desc, created_at desc), '[]'::jsonb) as items,
    count(*)::int as reports_with_discrepancy,
    coalesce(sum(delta_report_vs_claims), 0)::int as verified_delta
    from (
        select
            r.report_id,
            r.created_at,
            r.topic,
            r.verified_claims as report_verified_v1,
            count(mc.id) filter (where mc.verdict = 'verificado')::int as claim_verified_v1,
            count(mc.id) filter (where mc.veredicto_v2 = 'verificado')::int as claim_verified_v2,
            (r.verified_claims - count(mc.id) filter (where mc.verdict = 'verificado'))::int as delta_report_vs_claims
        from iae_reports r
        join iae_model_claims mc on mc.report_id = r.report_id
        where r.created_at < timestamp '2026-08-04 00:00:00'
        group by r.report_id, r.created_at, r.topic, r.verified_claims
        having r.verified_claims <> count(mc.id) filter (where mc.verdict = 'verificado')
    ) q
)
select jsonb_pretty(jsonb_build_object(
    'generated_at', now(),
    'serie_v1_corte', '2026-08-03',
    'serie_v2_calibracion', '2026-08-04 a 2026-08-05',
    'serie10_inicio', '2026-08-06',
    'scope', 'Serie V1 cerrada: reportes con created_at anterior a 2026-08-04 00:00:00',
    'inventory', jsonb_build_object(
        'reports_in_database', inv.reports,
        'report_level_claims_in_database', inv.total_claims
    ),
    'summary', jsonb_build_object(
        'reports', rl.reports,
        'alerts', rl.alerts,
        'v1_original', jsonb_build_object(
            'total_claims', rl.total_claims,
            'verified_claims', rl.verified_claims,
            'refuted_claims', rl.refuted_claims,
            'unknown_claims', rl.unknown_claims,
            'verification_rate', round((rl.verified_claims::numeric / nullif(rl.total_claims, 0)) * 100, 1)
        ),
        'v1_claim_level', jsonb_build_object(
            'total_claims', cl.total_claims,
            'verified_claims', cl.verified_claims,
            'refuted_claims', cl.refuted_claims,
            'unknown_claims', cl.unknown_claims,
            'verification_rate', round((cl.verified_claims::numeric / nullif(cl.total_claims, 0)) * 100, 1)
        ),
        'v2_revisada', jsonb_build_object(
            'total_claims', rl.total_claims_v2,
            'verified_claims', rl.verified_claims_v2,
            'refuted_claims', rl.refuted_claims_v2,
            'unknown_claims', rl.unknown_claims_v2,
            'verification_rate', round((rl.verified_claims_v2::numeric / nullif(rl.total_claims_v2, 0)) * 100, 1)
        ),
        'delta_v1_original_vs_claim_level', rl.verified_claims - cl.verified_claims
    ),
    'discrepancy', jsonb_build_object(
        'reports_with_discrepancy', d.reports_with_discrepancy,
        'verified_delta', d.verified_delta,
        'interpretation', 'Diferencia de agregacion: V1 original por reporte no coincide con suma claim-level. No implica baja sustantiva de verificabilidad.',
        'reports', d.items
    )
))
from report_level rl, claim_level cl, discrepancies d, inventory inv;
"""


def main() -> int:
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    cmd = ["runuser", "-u", "postgres", "--", "psql", "-d", "ia_evidencia", "-t", "-A", "-v", "ON_ERROR_STOP=1", "-c", SQL]
    proc = subprocess.run(cmd, text=True, capture_output=True)
    if proc.returncode != 0:
        sys.stderr.write(proc.stderr)
        return proc.returncode
    text = proc.stdout.strip()
    data = json.loads(text)
    # Nada se borra: si existe una version publicada anterior congelada, viaja
    # junto a los valores recalculados en vez de ser pisada (CHANGELOG 2026-09-20).
    if PUBLISHED_SNAPSHOT.exists():
        published = json.loads(PUBLISHED_SNAPSHOT.read_text(encoding="utf-8"))
        data["historial_publicado"] = [
            {
                "vigente_desde": "2026-08-27",
                "vigente_hasta": "2026-09-20",
                "citado_en": "Preprint IA en Evidencia (48,1% / 48,6% / 44,7%, calibracion no citable)",
                "motivo_del_cambio": (
                    "El importador a PostgreSQL identificaba claims por md5(claim_text) y descartaba el "
                    "segundo claim de las oraciones con dos metricas. En la Serie V1 faltaban 9 claims "
                    "(3 verificado, 6 sin_dato). La 'diferencia' entre nivel reporte y nivel claim era ese defecto."
                ),
                "summary": published.get("summary"),
                "discrepancy": published.get("discrepancy"),
                "generated_at": published.get("generated_at"),
            }
        ]
    OUTPUT.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"metricas metodologicas exportadas: {OUTPUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
