-- IA en Evidencia - Method V2 additive layer
-- V1 is preserved. V2 is stored in parallel fields and views.

begin;

alter table iae_model_claims add column if not exists veredicto_v2 text;
alter table iae_model_claims add column if not exists cambio text;
alter table iae_model_claims add column if not exists motivo_cambio text;
alter table iae_model_claims add column if not exists metodo_version text not null default 'V1';
create index if not exists idx_iae_model_claims_veredicto_v2 on iae_model_claims(veredicto_v2);
create index if not exists idx_iae_model_claims_cambio on iae_model_claims(cambio);
create index if not exists idx_iae_model_claims_metodo_version on iae_model_claims(metodo_version);

alter table iae_reports add column if not exists metodo_version text not null default 'V1';
alter table iae_reports add column if not exists serie_corte_fecha date;
alter table iae_reports add column if not exists total_claims_v2 integer;
alter table iae_reports add column if not exists verified_claims_v2 integer;
alter table iae_reports add column if not exists refuted_claims_v2 integer;
alter table iae_reports add column if not exists unknown_claims_v2 integer;
create index if not exists idx_iae_reports_metodo_version on iae_reports(metodo_version);

alter table iae_daily_snapshots add column if not exists total_claims_v2 integer;
alter table iae_daily_snapshots add column if not exists verified_claims_v2 integer;
alter table iae_daily_snapshots add column if not exists refuted_claims_v2 integer;
alter table iae_daily_snapshots add column if not exists unknown_claims_v2 integer;
alter table iae_daily_snapshots add column if not exists global_verification_rate_v2 numeric;
alter table iae_daily_snapshots add column if not exists global_unknown_rate_v2 numeric;
alter table iae_daily_snapshots add column if not exists global_refutation_rate_v2 numeric;
alter table iae_daily_snapshots add column if not exists cumulative_total_claims_v2 integer;
alter table iae_daily_snapshots add column if not exists cumulative_verified_claims_v2 integer;
alter table iae_daily_snapshots add column if not exists cumulative_refuted_claims_v2 integer;
alter table iae_daily_snapshots add column if not exists cumulative_unknown_claims_v2 integer;

alter table iae_daily_alert_snapshots add column if not exists total_claims_v2 integer;
alter table iae_daily_alert_snapshots add column if not exists verified_claims_v2 integer;
alter table iae_daily_alert_snapshots add column if not exists refuted_claims_v2 integer;
alter table iae_daily_alert_snapshots add column if not exists unknown_claims_v2 integer;

with constants as (
    select date '2026-08-03' as v1_cutoff, date '2026-08-04' as v2_start
)
update iae_reports r
set
    serie_corte_fecha = c.v1_cutoff,
    metodo_version = case
        when r.created_at::date <= c.v1_cutoff then 'V1'
        else 'V2'
    end
from constants c;

with constants as (
    select date '2026-08-03' as v1_cutoff, date '2026-08-04' as v2_start
), claim_versions as (
    select
        mc.id,
        r.created_at::date as report_date,
        case when r.created_at::date <= c.v1_cutoff then 'V1' else 'V2' end as serie_metodo_version,
        'V2' as metodo_version,
        coalesce(mc.veredicto_v2, mc.verdict) as veredicto_v2
    from iae_model_claims mc
    join iae_reports r on r.report_id = mc.report_id
    cross join constants c
)
update iae_model_claims mc
set
    metodo_version = cv.metodo_version,
    veredicto_v2 = cv.veredicto_v2,
    cambio = case
        when mc.verdict = cv.veredicto_v2 then 'igual'
        else mc.verdict || '_a_' || cv.veredicto_v2
    end,
    motivo_cambio = case
        when coalesce(mc.raw, '{}'::jsonb) ? 'revision_humana' then mc.motivo_cambio
        when mc.verdict = cv.veredicto_v2 and cv.serie_metodo_version = 'V1' then 'sin cambio - relectura V2 inicial'
        when mc.verdict = cv.veredicto_v2 and cv.serie_metodo_version = 'V2' then 'metodo V2 directo'
        else 'criterio V2 aplicado'
    end,
    raw = coalesce(mc.raw, '{}'::jsonb) || jsonb_build_object(
        'veredicto_v2', cv.veredicto_v2,
        'cambio', case when mc.verdict = cv.veredicto_v2 then 'igual' else mc.verdict || '_a_' || cv.veredicto_v2 end,
        'motivo_cambio', case
            when coalesce(mc.raw, '{}'::jsonb) ? 'revision_humana' then mc.motivo_cambio
            when mc.verdict = cv.veredicto_v2 and cv.serie_metodo_version = 'V1' then 'sin cambio - relectura V2 inicial'
            when mc.verdict = cv.veredicto_v2 and cv.serie_metodo_version = 'V2' then 'metodo V2 directo'
            else 'criterio V2 aplicado'
        end,
        'metodo_version', cv.metodo_version,
        'serie_metodo_version', cv.serie_metodo_version,
        'serie_v1_corte', '2026-08-03',
        'serie_v2_inicio', '2026-08-04'
    )
from claim_versions cv
where mc.id = cv.id;

with claim_counts as (
    select
        report_id,
        count(*)::integer as total_claims_v2,
        count(*) filter (where veredicto_v2 = 'verificado')::integer as verified_claims_v2,
        count(*) filter (where veredicto_v2 = 'refutado')::integer as refuted_claims_v2,
        count(*) filter (where coalesce(veredicto_v2, 'sin_dato') in ('sin_dato', 'orientativo'))::integer as unknown_claims_v2
    from iae_model_claims
    group by report_id
)
update iae_reports r
set
    total_claims_v2 = coalesce(cc.total_claims_v2, r.total_claims),
    verified_claims_v2 = coalesce(cc.verified_claims_v2, r.verified_claims),
    refuted_claims_v2 = coalesce(cc.refuted_claims_v2, r.refuted_claims),
    unknown_claims_v2 = coalesce(cc.unknown_claims_v2, r.unknown_claims),
    raw = coalesce(r.raw, '{}'::jsonb) || jsonb_build_object(
        'metodo_version', r.metodo_version,
        'serie_v1_corte', '2026-08-03',
        'serie_v2_inicio', '2026-08-04',
        'v1_original', jsonb_build_object(
            'total_claims', r.total_claims,
            'verified_claims', r.verified_claims,
            'refuted_claims', r.refuted_claims,
            'unknown_claims', r.unknown_claims
        ),
        'v2_retrospectiva', jsonb_build_object(
            'total_claims', coalesce(cc.total_claims_v2, r.total_claims),
            'verified_claims', coalesce(cc.verified_claims_v2, r.verified_claims),
            'refuted_claims', coalesce(cc.refuted_claims_v2, r.refuted_claims),
            'unknown_claims', coalesce(cc.unknown_claims_v2, r.unknown_claims)
        )
    )
from claim_counts cc
where r.report_id = cc.report_id;

update iae_reports r
set
    total_claims_v2 = coalesce(total_claims_v2, total_claims),
    verified_claims_v2 = coalesce(verified_claims_v2, verified_claims),
    refuted_claims_v2 = coalesce(refuted_claims_v2, refuted_claims),
    unknown_claims_v2 = coalesce(unknown_claims_v2, unknown_claims)
where total_claims_v2 is null;

create or replace view iae_v_report_metrics_v1_v2 as
select
    r.report_id,
    r.alert_id,
    r.topic,
    r.created_at,
    r.metodo_version,
    r.serie_corte_fecha,
    r.total_claims as total_claims_v1,
    r.verified_claims as verified_claims_v1,
    r.refuted_claims as refuted_claims_v1,
    r.unknown_claims as unknown_claims_v1,
    round((r.verified_claims::numeric / nullif(r.total_claims, 0)) * 100, 1) as verification_rate_v1,
    r.total_claims_v2,
    r.verified_claims_v2,
    r.refuted_claims_v2,
    r.unknown_claims_v2,
    round((r.verified_claims_v2::numeric / nullif(r.total_claims_v2, 0)) * 100, 1) as verification_rate_v2,
    r.evidence_letter,
    r.public_evidence_index,
    r.response_quality_score,
    r.dimension_coverage_rate
from iae_reports r
where r.estado_archivo is null;

drop view if exists iae_v_presentation_summary_v1_v2;
create or replace view iae_v_presentation_summary_v1_v2 as
with claim_level as (
    select
        count(*)::integer as total_claims_v1_claim_level,
        count(*) filter (where verdict = 'verificado')::integer as verified_claims_v1_claim_level,
        count(*) filter (where verdict = 'refutado')::integer as refuted_claims_v1_claim_level,
        count(*) filter (where coalesce(verdict, 'sin_dato') in ('sin_dato', 'orientativo'))::integer as unknown_claims_v1_claim_level
    from iae_model_claims mc
    join iae_reports r on r.report_id = mc.report_id and r.estado_archivo is null
)
select
    count(*) as reports,
    count(distinct alert_id) filter (where alert_id is not null) as alerts,
    sum(total_claims) as total_claims_v1,
    sum(verified_claims) as verified_claims_v1,
    sum(refuted_claims) as refuted_claims_v1,
    sum(unknown_claims) as unknown_claims_v1,
    round((sum(verified_claims)::numeric / nullif(sum(total_claims), 0)) * 100, 1) as global_verification_rate_v1,
    cl.total_claims_v1_claim_level,
    cl.verified_claims_v1_claim_level,
    cl.refuted_claims_v1_claim_level,
    cl.unknown_claims_v1_claim_level,
    round((cl.verified_claims_v1_claim_level::numeric / nullif(cl.total_claims_v1_claim_level, 0)) * 100, 1) as global_verification_rate_v1_claim_level,
    sum(verified_claims) - cl.verified_claims_v1_claim_level as verified_claims_v1_aggregation_delta,
    sum(total_claims_v2) as total_claims_v2,
    sum(verified_claims_v2) as verified_claims_v2,
    sum(refuted_claims_v2) as refuted_claims_v2,
    sum(unknown_claims_v2) as unknown_claims_v2,
    round((sum(verified_claims_v2)::numeric / nullif(sum(total_claims_v2), 0)) * 100, 1) as global_verification_rate_v2,
    date '2026-08-03' as serie_v1_corte,
    date '2026-08-04' as serie_v2_inicio,
    'V1 original conserva agregados historicos; V1 claim-level recalcula desde claims; V2 registra revisiones trazables.'::text as metric_note
from iae_reports, claim_level cl
where iae_reports.estado_archivo is null
group by cl.total_claims_v1_claim_level, cl.verified_claims_v1_claim_level, cl.refuted_claims_v1_claim_level, cl.unknown_claims_v1_claim_level;

with alert_v2 as (
    select
        das.snapshot_date,
        das.alert_id,
        coalesce(r.total_claims_v2, r.total_claims, das.total_claims) as total_claims_v2,
        coalesce(r.verified_claims_v2, r.verified_claims, das.verified_claims) as verified_claims_v2,
        coalesce(r.refuted_claims_v2, r.refuted_claims, das.refuted_claims) as refuted_claims_v2,
        coalesce(r.unknown_claims_v2, r.unknown_claims, das.unknown_claims) as unknown_claims_v2
    from iae_daily_alert_snapshots das
    left join iae_reports r on r.report_id = das.report_id
)
update iae_daily_alert_snapshots das
set
    total_claims_v2 = av.total_claims_v2,
    verified_claims_v2 = av.verified_claims_v2,
    refuted_claims_v2 = av.refuted_claims_v2,
    unknown_claims_v2 = av.unknown_claims_v2,
    raw = coalesce(das.raw, '{}'::jsonb) || jsonb_build_object(
        'v1_original', jsonb_build_object(
            'total_claims', das.total_claims,
            'verified_claims', das.verified_claims,
            'refuted_claims', das.refuted_claims,
            'unknown_claims', das.unknown_claims
        ),
        'v2_retrospectiva', jsonb_build_object(
            'total_claims', av.total_claims_v2,
            'verified_claims', av.verified_claims_v2,
            'refuted_claims', av.refuted_claims_v2,
            'unknown_claims', av.unknown_claims_v2
        )
    )
from alert_v2 av
where das.snapshot_date = av.snapshot_date
  and das.alert_id = av.alert_id;

with daily_v2 as (
    select
        snapshot_date,
        coalesce(sum(total_claims_v2), 0)::integer as total_claims_v2,
        coalesce(sum(verified_claims_v2), 0)::integer as verified_claims_v2,
        coalesce(sum(refuted_claims_v2), 0)::integer as refuted_claims_v2,
        coalesce(sum(unknown_claims_v2), 0)::integer as unknown_claims_v2,
        round((sum(verified_claims_v2)::numeric / nullif(sum(total_claims_v2), 0)) * 100, 1) as global_verification_rate_v2,
        round((sum(unknown_claims_v2)::numeric / nullif(sum(total_claims_v2), 0)) * 100, 1) as global_unknown_rate_v2,
        round((sum(refuted_claims_v2)::numeric / nullif(sum(total_claims_v2), 0)) * 100, 1) as global_refutation_rate_v2
    from iae_daily_alert_snapshots
    group by snapshot_date
), cumulative_v2 as (
    select
        sum(total_claims_v2)::integer as cumulative_total_claims_v2,
        sum(verified_claims_v2)::integer as cumulative_verified_claims_v2,
        sum(refuted_claims_v2)::integer as cumulative_refuted_claims_v2,
        sum(unknown_claims_v2)::integer as cumulative_unknown_claims_v2
    from iae_reports
)
update iae_daily_snapshots ds
set
    total_claims_v2 = dv.total_claims_v2,
    verified_claims_v2 = dv.verified_claims_v2,
    refuted_claims_v2 = dv.refuted_claims_v2,
    unknown_claims_v2 = dv.unknown_claims_v2,
    global_verification_rate_v2 = dv.global_verification_rate_v2,
    global_unknown_rate_v2 = dv.global_unknown_rate_v2,
    global_refutation_rate_v2 = dv.global_refutation_rate_v2,
    cumulative_total_claims_v2 = cv.cumulative_total_claims_v2,
    cumulative_verified_claims_v2 = cv.cumulative_verified_claims_v2,
    cumulative_refuted_claims_v2 = cv.cumulative_refuted_claims_v2,
    cumulative_unknown_claims_v2 = cv.cumulative_unknown_claims_v2,
    raw = coalesce(ds.raw, '{}'::jsonb) || jsonb_build_object(
        'v1_original', jsonb_build_object(
            'total_claims', ds.total_claims,
            'verified_claims', ds.verified_claims,
            'refuted_claims', ds.refuted_claims,
            'unknown_claims', ds.unknown_claims,
            'global_verification_rate', ds.global_verification_rate
        ),
        'v2_retrospectiva', jsonb_build_object(
            'total_claims', dv.total_claims_v2,
            'verified_claims', dv.verified_claims_v2,
            'refuted_claims', dv.refuted_claims_v2,
            'unknown_claims', dv.unknown_claims_v2,
            'global_verification_rate', dv.global_verification_rate_v2
        )
    )
from daily_v2 dv
cross join cumulative_v2 cv
where ds.snapshot_date = dv.snapshot_date;

commit;

select * from iae_v_presentation_summary_v1_v2;
