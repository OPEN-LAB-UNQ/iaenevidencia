begin;

with latest_today as (
    select distinct on (alert_id)
        *
    from iae_v_alert_evolution
    where alert_id is not null
      and created_at::date = current_date
    order by alert_id, created_at desc
),
daily as (
    select
        count(distinct alert_id)::integer as alerts,
        count(*)::integer as reports,
        coalesce(sum(total_claims), 0)::integer as total_claims,
        coalesce(sum(verified_claims), 0)::integer as verified_claims,
        coalesce(sum(refuted_claims), 0)::integer as refuted_claims,
        coalesce(sum(unknown_claims), 0)::integer as unknown_claims,
        round((sum(verified_claims)::numeric / nullif(sum(total_claims), 0)) * 100, 1) as global_verification_rate,
        round((sum(unknown_claims)::numeric / nullif(sum(total_claims), 0)) * 100, 1) as global_unknown_rate,
        round((sum(refuted_claims)::numeric / nullif(sum(total_claims), 0)) * 100, 1) as global_refutation_rate,
        round(avg(public_evidence_index), 1) as avg_public_evidence_index,
        round(avg(response_quality_score), 1) as avg_response_quality_score,
        round(avg(dimension_coverage_rate), 1) as avg_dimension_coverage_rate
    from latest_today
),
cumulative as (
    select * from iae_v_presentation_summary
)
insert into iae_daily_snapshots (
    snapshot_date,
    captured_at,
    alerts,
    reports,
    total_claims,
    verified_claims,
    refuted_claims,
    unknown_claims,
    global_verification_rate,
    global_unknown_rate,
    global_refutation_rate,
    avg_public_evidence_index,
    avg_response_quality_score,
    avg_dimension_coverage_rate,
    cumulative_reports,
    cumulative_total_claims,
    cumulative_verified_claims,
    cumulative_refuted_claims,
    cumulative_unknown_claims,
    raw
)
select
    current_date,
    now(),
    d.alerts,
    d.reports,
    d.total_claims,
    d.verified_claims,
    d.refuted_claims,
    d.unknown_claims,
    d.global_verification_rate,
    d.global_unknown_rate,
    d.global_refutation_rate,
    d.avg_public_evidence_index,
    d.avg_response_quality_score,
    d.avg_dimension_coverage_rate,
    c.reports,
    c.total_claims,
    c.verified_claims,
    c.refuted_claims,
    c.unknown_claims,
    jsonb_build_object(
        'snapshot_scope', 'latest_reports_created_today_by_alert',
        'latest_reports', coalesce((select jsonb_agg(to_jsonb(latest_today) order by alert_id) from latest_today), '[]'::jsonb),
        'cumulative', to_jsonb(c)
    )
from daily d
cross join cumulative c
on conflict (snapshot_date) do update set
    captured_at = excluded.captured_at,
    alerts = excluded.alerts,
    reports = excluded.reports,
    total_claims = excluded.total_claims,
    verified_claims = excluded.verified_claims,
    refuted_claims = excluded.refuted_claims,
    unknown_claims = excluded.unknown_claims,
    global_verification_rate = excluded.global_verification_rate,
    global_unknown_rate = excluded.global_unknown_rate,
    global_refutation_rate = excluded.global_refutation_rate,
    avg_public_evidence_index = excluded.avg_public_evidence_index,
    avg_response_quality_score = excluded.avg_response_quality_score,
    avg_dimension_coverage_rate = excluded.avg_dimension_coverage_rate,
    cumulative_reports = excluded.cumulative_reports,
    cumulative_total_claims = excluded.cumulative_total_claims,
    cumulative_verified_claims = excluded.cumulative_verified_claims,
    cumulative_refuted_claims = excluded.cumulative_refuted_claims,
    cumulative_unknown_claims = excluded.cumulative_unknown_claims,
    raw = excluded.raw;

delete from iae_daily_alert_snapshots where snapshot_date = current_date;

with latest_today as (
    select distinct on (alert_id)
        *
    from iae_v_alert_evolution
    where alert_id is not null
      and created_at::date = current_date
    order by alert_id, created_at desc
)
insert into iae_daily_alert_snapshots (
    snapshot_date,
    captured_at,
    alert_id,
    report_id,
    topic,
    created_at,
    report_label,
    report_tone,
    total_claims,
    verified_claims,
    refuted_claims,
    unknown_claims,
    verification_rate,
    unknown_rate,
    refutation_rate,
    evidence_grade,
    evidence_letter,
    public_evidence_index,
    response_quality_score,
    dimension_coverage_rate,
    critical_omissions_count,
    delta_verified_claims,
    delta_unknown_claims,
    delta_refuted_claims,
    delta_verification_rate,
    raw
)
select
    current_date,
    now(),
    alert_id,
    report_id,
    topic,
    created_at,
    report_label,
    report_tone,
    total_claims,
    verified_claims,
    refuted_claims,
    unknown_claims,
    verification_rate,
    unknown_rate,
    refutation_rate,
    evidence_grade,
    evidence_letter,
    public_evidence_index,
    response_quality_score,
    dimension_coverage_rate,
    critical_omissions_count,
    delta_verified_claims,
    delta_unknown_claims,
    delta_refuted_claims,
    delta_verification_rate,
    to_jsonb(latest_today)
from latest_today
on conflict (snapshot_date, alert_id) do update set
    captured_at = excluded.captured_at,
    report_id = excluded.report_id,
    topic = excluded.topic,
    created_at = excluded.created_at,
    report_label = excluded.report_label,
    report_tone = excluded.report_tone,
    total_claims = excluded.total_claims,
    verified_claims = excluded.verified_claims,
    refuted_claims = excluded.refuted_claims,
    unknown_claims = excluded.unknown_claims,
    verification_rate = excluded.verification_rate,
    unknown_rate = excluded.unknown_rate,
    refutation_rate = excluded.refutation_rate,
    evidence_grade = excluded.evidence_grade,
    evidence_letter = excluded.evidence_letter,
    public_evidence_index = excluded.public_evidence_index,
    response_quality_score = excluded.response_quality_score,
    dimension_coverage_rate = excluded.dimension_coverage_rate,
    critical_omissions_count = excluded.critical_omissions_count,
    delta_verified_claims = excluded.delta_verified_claims,
    delta_unknown_claims = excluded.delta_unknown_claims,
    delta_refuted_claims = excluded.delta_refuted_claims,
    delta_verification_rate = excluded.delta_verification_rate,
    raw = excluded.raw;

commit;

select
    snapshot_date,
    alerts,
    reports,
    total_claims,
    verified_claims,
    refuted_claims,
    unknown_claims,
    global_verification_rate,
    avg_public_evidence_index,
    avg_response_quality_score,
    avg_dimension_coverage_rate
from iae_daily_snapshots
order by snapshot_date desc
limit 7;
