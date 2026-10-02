-- Etiqueta de serie (V1-cierre ... V6-preregistrada) tal como la lleva cada
-- reporte JSON, y espejo fiel de data/human_reviews.jsonl.
-- Idempotente; lo corre scripts/refresh_postgres.sh al final.
-- Ver CHANGELOG 2026-10-02.
begin;

alter table iae_reports add column if not exists serie text;
alter table iae_model_claims add column if not exists serie text;

-- iae_reports.serie la escribe scripts/import_reports_to_postgres.py desde el
-- JSON en disco (raw->>'metodo_version' no sirve: method_v2_schema.sql lo pisa
-- con V1/V2). Los 18 reportes apartados el 16/08/2026 no estan en data/reports:
-- eran corridas del dia 1 de V4 (CHANGELOG 2026-09-20, seccion 4b).
update iae_reports
set serie = 'V4-control-humano-integrado'
where estado_archivo = 'descartado_reset_v4' and serie is distinct from 'V4-control-humano-integrado';

update iae_model_claims mc
set serie = r.serie
from iae_reports r
where r.report_id = mc.report_id and mc.serie is distinct from r.serie;

create index if not exists idx_iae_reports_serie on iae_reports(serie);
create index if not exists idx_iae_model_claims_serie on iae_model_claims(serie);

-- Espejo de human_reviews.jsonl: una fila por linea del archivo, sin mapear
-- el vocabulario humano a veredicto_v2. iae_human_claim_reviews (metodo V2)
-- no se toca. Si una (report_id, claim_key) tiene varias lineas, la vigente
-- es la de mayor line_no, igual que en la app.
create table if not exists iae_human_reviews_jsonl (
    id bigserial primary key,
    line_no integer not null,
    report_id text not null,
    claim_key text not null,
    model_name text,
    claim_index integer,
    claim_id bigint references iae_model_claims(id) on delete set null,
    serie text,
    claim_text text,
    veredicto_humano text not null,
    tipo_error text,
    comentario text,
    revisor text,
    source_file text,
    review_batch text,
    reviewed_at text,
    raw jsonb not null,
    imported_at timestamp not null default now(),
    unique (report_id, claim_key, line_no)
);
create index if not exists idx_iae_hr_jsonl_report on iae_human_reviews_jsonl(report_id, claim_key);
create index if not exists idx_iae_hr_jsonl_serie on iae_human_reviews_jsonl(serie, veredicto_humano);

-- Ultima revision vigente por claim.
create or replace view iae_v_human_review_vigente as
select distinct on (report_id, claim_key) *
from iae_human_reviews_jsonl
order by report_id, claim_key, line_no desc;

-- Resumen por serie: reportes, claims por veredicto automatico y cobertura
-- de revision humana. Excluye reportes apartados (estado_archivo).
create or replace view iae_v_serie_summary as
select
    r.serie,
    count(distinct r.report_id) as reports,
    min(r.created_at)::date as desde,
    max(r.created_at)::date as hasta,
    count(mc.id) as claims,
    count(mc.id) filter (where mc.verdict = 'verificado') as verificado,
    count(mc.id) filter (where mc.verdict = 'refutado') as refutado,
    count(mc.id) filter (where mc.verdict = 'sin_dato') as sin_dato,
    count(hv.id) as claims_con_revision_humana
from iae_reports r
left join iae_model_claims mc on mc.report_id = r.report_id
left join iae_v_human_review_vigente hv on hv.claim_id = mc.id
where r.estado_archivo is null
group by r.serie
order by min(r.created_at);

update iae_human_reviews_jsonl h
set serie = r.serie
from iae_reports r
where r.report_id = h.report_id and h.serie is distinct from r.serie;

commit;
