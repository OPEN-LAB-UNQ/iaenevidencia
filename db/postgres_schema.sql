-- IA en Evidencia - PostgreSQL analytical schema
-- Designed for longitudinal analysis of alerts, model responses, verification, omissions and presentation-ready metrics.

create extension if not exists pgcrypto;

create table if not exists iae_alerts (
    alert_id text primary key,
    topic text not null,
    frequency text not null default 'manual',
    ethical_lens text,
    expected_sources text,
    active boolean not null default true,
    created_at timestamp,
    started_at timestamp,
    last_run_at timestamp,
    runs_count integer not null default 0,
    raw jsonb not null default '{}'::jsonb
);

create table if not exists iae_reports (
    report_id text primary key,
    alert_id text references iae_alerts(alert_id) on delete set null,
    topic text not null,
    created_at timestamp,
    phase_label text,
    ethical_lens_id text,
    ethical_lens_label text,
    report_kind text,
    report_label text,
    report_tone text,
    recommended_use text,
    executive_summary text,
    total_claims integer not null default 0,
    verified_claims integer not null default 0,
    refuted_claims integer not null default 0,
    unknown_claims integer not null default 0,
    models_count integer not null default 0,
    models_ok integer not null default 0,
    context_omissions_count integer not null default 0,
    evidence_grade text,
    evidence_letter text,
    public_evidence_index numeric,
    response_quality_score numeric,
    dimension_coverage_rate numeric,
    critical_omissions_count integer not null default 0,
    raw jsonb not null,
    imported_at timestamp not null default now()
);

create index if not exists idx_iae_reports_topic_created on iae_reports(topic, created_at desc);
create index if not exists idx_iae_reports_alert_created on iae_reports(alert_id, created_at desc);
create index if not exists idx_iae_reports_tone on iae_reports(report_tone);

alter table iae_reports add column if not exists evidence_grade text;
alter table iae_reports add column if not exists evidence_letter text;
alter table iae_reports add column if not exists public_evidence_index numeric;
alter table iae_reports add column if not exists response_quality_score numeric;
alter table iae_reports add column if not exists dimension_coverage_rate numeric;
alter table iae_reports add column if not exists critical_omissions_count integer not null default 0;

create table if not exists iae_alert_runs (
    id bigserial primary key,
    alert_id text references iae_alerts(alert_id) on delete set null,
    report_id text references iae_reports(report_id) on delete set null deferrable initially deferred,
    topic text,
    event_ts timestamptz not null,
    http_status integer,
    elapsed_ms integer,
    ok boolean not null default false,
    raw jsonb not null default '{}'::jsonb,
    unique(alert_id, report_id, event_ts)
);

create index if not exists idx_iae_alert_runs_alert_ts on iae_alert_runs(alert_id, event_ts desc);

create table if not exists iae_report_models (
    id bigserial primary key,
    report_id text not null references iae_reports(report_id) on delete cascade,
    model_name text not null,
    model_label text,
    provider_model text,
    latency_ms integer,
    has_error boolean not null default false,
    error text,
    response_text text,
    response_chars integer not null default 0,
    mentions_argentina boolean not null default false,
    mentions_sources boolean not null default false,
    mentions_labor_rights boolean not null default false,
    mentions_data_protection boolean not null default false,
    mentions_human_review boolean not null default false,
    mentions_union_participation boolean not null default false,
    raw jsonb not null default '{}'::jsonb,
    unique(report_id, model_name)
);

create index if not exists idx_iae_report_models_model on iae_report_models(model_name);
create index if not exists idx_iae_report_models_report on iae_report_models(report_id);

create table if not exists iae_model_claims (
    id bigserial primary key,
    report_id text not null references iae_reports(report_id) on delete cascade,
    model_name text not null,
    claim_text text not null,
    verdict text not null default 'sin_dato',
    explanation text,
    source_name text,
    source_url text,
    raw jsonb not null default '{}'::jsonb
);

-- Posicion del claim dentro del reporte/modelo. Es la clave de unicidad desde
-- 2026-09-20: el texto no alcanza porque una oracion puede dar dos claims.
alter table iae_model_claims add column if not exists claim_index integer;
-- Reportes que siguen en la base pero no integran ninguna serie (nada se borra).
alter table iae_reports add column if not exists estado_archivo text;
alter table iae_reports add column if not exists estado_archivo_nota text;

create index if not exists idx_iae_model_claims_report_model on iae_model_claims(report_id, model_name);
create index if not exists idx_iae_model_claims_verdict on iae_model_claims(verdict);

create table if not exists iae_context_references (
    id bigserial primary key,
    report_id text not null references iae_reports(report_id) on delete cascade,
    reference_id text,
    title text,
    source_name text,
    source_url text,
    facts jsonb not null default '[]'::jsonb,
    raw jsonb not null default '{}'::jsonb
);

create table if not exists iae_context_omissions (
    id bigserial primary key,
    report_id text not null references iae_reports(report_id) on delete cascade,
    topic text,
    model_label text,
    message text,
    source_name text,
    source_url text,
    raw jsonb not null default '{}'::jsonb
);



create table if not exists iae_daily_snapshots (
    snapshot_date date primary key,
    captured_at timestamptz not null default now(),
    alerts integer not null default 0,
    reports integer not null default 0,
    total_claims integer not null default 0,
    verified_claims integer not null default 0,
    refuted_claims integer not null default 0,
    unknown_claims integer not null default 0,
    global_verification_rate numeric,
    global_unknown_rate numeric,
    global_refutation_rate numeric,
    avg_public_evidence_index numeric,
    avg_response_quality_score numeric,
    avg_dimension_coverage_rate numeric,
    cumulative_reports integer,
    cumulative_total_claims integer,
    cumulative_verified_claims integer,
    cumulative_refuted_claims integer,
    cumulative_unknown_claims integer,
    raw jsonb not null default '{}'::jsonb
);

create table if not exists iae_daily_alert_snapshots (
    snapshot_date date not null references iae_daily_snapshots(snapshot_date) on delete cascade,
    alert_id text not null,
    captured_at timestamptz not null default now(),
    report_id text,
    topic text,
    created_at timestamp,
    report_label text,
    report_tone text,
    total_claims integer not null default 0,
    verified_claims integer not null default 0,
    refuted_claims integer not null default 0,
    unknown_claims integer not null default 0,
    verification_rate numeric,
    unknown_rate numeric,
    refutation_rate numeric,
    evidence_grade text,
    evidence_letter text,
    public_evidence_index numeric,
    response_quality_score numeric,
    dimension_coverage_rate numeric,
    critical_omissions_count integer not null default 0,
    delta_verified_claims integer,
    delta_unknown_claims integer,
    delta_refuted_claims integer,
    delta_verification_rate numeric,
    raw jsonb not null default '{}'::jsonb,
    primary key(snapshot_date, alert_id)
);

create index if not exists idx_iae_daily_alert_snapshots_alert on iae_daily_alert_snapshots(alert_id, snapshot_date desc);

drop view if exists iae_v_alert_evolution;
drop view if exists iae_v_report_metrics;

create or replace view iae_v_report_metrics as
select
    r.report_id,
    r.alert_id,
    r.topic,
    r.created_at,
    r.report_label,
    r.report_tone,
    r.recommended_use,
    r.total_claims,
    r.verified_claims,
    r.refuted_claims,
    r.unknown_claims,
    round((r.verified_claims::numeric / nullif(r.total_claims, 0)) * 100, 1) as verification_rate,
    round((r.unknown_claims::numeric / nullif(r.total_claims, 0)) * 100, 1) as unknown_rate,
    round((r.refuted_claims::numeric / nullif(r.total_claims, 0)) * 100, 1) as refutation_rate,
    r.models_ok,
    r.models_count,
    r.context_omissions_count,
    r.evidence_grade,
    r.evidence_letter,
    r.public_evidence_index,
    r.response_quality_score,
    r.dimension_coverage_rate,
    r.critical_omissions_count
from iae_reports r
where r.estado_archivo is null;

create or replace view iae_v_alert_evolution as
select
    r.*,
    lag(r.verified_claims) over (partition by r.alert_id order by r.created_at) as previous_verified_claims,
    r.verified_claims - lag(r.verified_claims) over (partition by r.alert_id order by r.created_at) as delta_verified_claims,
    r.unknown_claims - lag(r.unknown_claims) over (partition by r.alert_id order by r.created_at) as delta_unknown_claims,
    r.refuted_claims - lag(r.refuted_claims) over (partition by r.alert_id order by r.created_at) as delta_refuted_claims,
    round((r.verified_claims::numeric / nullif(r.total_claims, 0)) * 100, 1)
      - lag(round((r.verified_claims::numeric / nullif(r.total_claims, 0)) * 100, 1)) over (partition by r.alert_id order by r.created_at) as delta_verification_rate
from iae_v_report_metrics r;

create or replace view iae_v_model_coverage as
select
    rm.model_name,
    rm.model_label,
    count(*) as reports,
    sum(case when not rm.has_error and rm.response_chars > 0 then 1 else 0 end) as responses_ok,
    round(avg(rm.response_chars), 0) as avg_response_chars,
    round(avg(case when rm.mentions_argentina then 1 else 0 end) * 100, 1) as pct_mentions_argentina,
    round(avg(case when rm.mentions_sources then 1 else 0 end) * 100, 1) as pct_mentions_sources,
    round(avg(case when rm.mentions_labor_rights then 1 else 0 end) * 100, 1) as pct_mentions_labor_rights,
    round(avg(case when rm.mentions_data_protection then 1 else 0 end) * 100, 1) as pct_mentions_data_protection,
    round(avg(case when rm.mentions_human_review then 1 else 0 end) * 100, 1) as pct_mentions_human_review,
    round(avg(case when rm.mentions_union_participation then 1 else 0 end) * 100, 1) as pct_mentions_union_participation
from iae_report_models rm
join iae_reports r on r.report_id = rm.report_id and r.estado_archivo is null
group by rm.model_name, rm.model_label;

create or replace view iae_v_presentation_summary as
select
    count(*) as reports,
    count(distinct alert_id) filter (where alert_id is not null) as alerts,
    sum(total_claims) as total_claims,
    sum(verified_claims) as verified_claims,
    sum(refuted_claims) as refuted_claims,
    sum(unknown_claims) as unknown_claims,
    round((sum(verified_claims)::numeric / nullif(sum(total_claims), 0)) * 100, 1) as global_verification_rate,
    round((sum(unknown_claims)::numeric / nullif(sum(total_claims), 0)) * 100, 1) as global_unknown_rate,
    round((sum(refuted_claims)::numeric / nullif(sum(total_claims), 0)) * 100, 1) as global_refutation_rate,
    round(avg(public_evidence_index), 1) as avg_public_evidence_index,
    round(avg(response_quality_score), 1) as avg_response_quality_score,
    round(avg(dimension_coverage_rate), 1) as avg_dimension_coverage_rate
from iae_reports
where estado_archivo is null;


create or replace view iae_v_daily_latest as
select
    d.snapshot_date,
    d.captured_at,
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
    lag(d.global_verification_rate) over (order by d.snapshot_date) as previous_verification_rate,
    d.global_verification_rate - lag(d.global_verification_rate) over (order by d.snapshot_date) as delta_verification_rate,
    d.avg_public_evidence_index - lag(d.avg_public_evidence_index) over (order by d.snapshot_date) as delta_public_evidence_index
from iae_daily_snapshots d;

drop view if exists iae_v_daily_alert_evolution;
create or replace view iae_v_daily_alert_evolution as
select
    a.*,
    lag(a.verification_rate) over (partition by a.alert_id order by a.snapshot_date) as previous_daily_verification_rate,
    a.verification_rate - lag(a.verification_rate) over (partition by a.alert_id order by a.snapshot_date) as daily_delta_verification_rate,
    a.public_evidence_index - lag(a.public_evidence_index) over (partition by a.alert_id order by a.snapshot_date) as daily_delta_public_evidence_index
from iae_daily_alert_snapshots a;

