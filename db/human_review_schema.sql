-- IA en Evidencia - human review layer for Method V2
-- Additive only: V1 verdicts remain untouched. Human review updates only V2 fields.

begin;

create table if not exists iae_human_claim_reviews (
    id bigserial primary key,
    claim_id bigint not null references iae_model_claims(id) on delete cascade,
    report_id text not null references iae_reports(report_id) on delete cascade,
    model_name text not null,
    claim_text text not null,
    verdict_v1 text not null,
    veredicto_v2 text not null check (veredicto_v2 in ('verificado', 'refutado', 'sin_dato', 'orientativo')),
    cambio text not null,
    motivo_cambio text not null,
    reviewer text not null default 'controlador_humano',
    source_name text,
    source_url text,
    evidence_note text,
    review_status text not null default 'aplicada',
    metodo_version text not null default 'V2',
    created_at timestamptz not null default now(),
    raw jsonb not null default '{}'::jsonb
);

create index if not exists idx_iae_human_claim_reviews_claim on iae_human_claim_reviews(claim_id, created_at desc);
create index if not exists idx_iae_human_claim_reviews_report on iae_human_claim_reviews(report_id, created_at desc);
create index if not exists idx_iae_human_claim_reviews_veredicto_v2 on iae_human_claim_reviews(veredicto_v2);

create or replace function iae_refresh_v2_aggregates()
returns void
language plpgsql
as $$
begin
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
            coalesce(sum(unknown_claims_v2), 0)::integer as unknown_claims_v2
        from iae_daily_alert_snapshots
        group by snapshot_date
    ), cumulative_v2 as (
        select
            snapshot_date,
            total_claims_v2,
            verified_claims_v2,
            refuted_claims_v2,
            unknown_claims_v2,
            sum(total_claims_v2) over (order by snapshot_date)::integer as cumulative_total_claims_v2,
            sum(verified_claims_v2) over (order by snapshot_date)::integer as cumulative_verified_claims_v2,
            sum(refuted_claims_v2) over (order by snapshot_date)::integer as cumulative_refuted_claims_v2,
            sum(unknown_claims_v2) over (order by snapshot_date)::integer as cumulative_unknown_claims_v2
        from daily_v2
    )
    update iae_daily_snapshots ds
    set
        total_claims_v2 = cv.total_claims_v2,
        verified_claims_v2 = cv.verified_claims_v2,
        refuted_claims_v2 = cv.refuted_claims_v2,
        unknown_claims_v2 = cv.unknown_claims_v2,
        global_verification_rate_v2 = round((cv.verified_claims_v2::numeric / nullif(cv.total_claims_v2, 0)) * 100, 1),
        global_unknown_rate_v2 = round((cv.unknown_claims_v2::numeric / nullif(cv.total_claims_v2, 0)) * 100, 1),
        global_refutation_rate_v2 = round((cv.refuted_claims_v2::numeric / nullif(cv.total_claims_v2, 0)) * 100, 1),
        cumulative_total_claims_v2 = cv.cumulative_total_claims_v2,
        cumulative_verified_claims_v2 = cv.cumulative_verified_claims_v2,
        cumulative_refuted_claims_v2 = cv.cumulative_refuted_claims_v2,
        cumulative_unknown_claims_v2 = cv.cumulative_unknown_claims_v2,
        raw = coalesce(ds.raw, '{}'::jsonb) || jsonb_build_object(
            'v2_retrospectiva', jsonb_build_object(
                'total_claims', cv.total_claims_v2,
                'verified_claims', cv.verified_claims_v2,
                'refuted_claims', cv.refuted_claims_v2,
                'unknown_claims', cv.unknown_claims_v2
            )
        )
    from cumulative_v2 cv
    where ds.snapshot_date = cv.snapshot_date;
end;
$$;

create or replace function iae_apply_human_review(
    p_claim_id bigint,
    p_veredicto_v2 text,
    p_motivo_cambio text,
    p_reviewer text default 'controlador_humano',
    p_source_name text default null,
    p_source_url text default null,
    p_evidence_note text default null
)
returns table(review_id bigint, claim_id bigint, verdict_v1 text, veredicto_v2 text, cambio text)
language plpgsql
as $$
declare
    v_claim iae_model_claims%rowtype;
    v_cambio text;
    v_review_id bigint;
begin
    if p_veredicto_v2 not in ('verificado', 'refutado', 'sin_dato', 'orientativo') then
        raise exception 'veredicto_v2 invalido: %', p_veredicto_v2;
    end if;

    select * into v_claim
    from iae_model_claims
    where id = p_claim_id
    for update;

    if not found then
        raise exception 'claim_id no encontrado: %', p_claim_id;
    end if;

    v_cambio := case
        when v_claim.verdict = p_veredicto_v2 then 'igual'
        else v_claim.verdict || '_a_' || p_veredicto_v2
    end;

    update iae_model_claims mc
    set
        veredicto_v2 = p_veredicto_v2,
        cambio = v_cambio,
        motivo_cambio = p_motivo_cambio,
        metodo_version = 'V2',
        source_name = coalesce(p_source_name, mc.source_name),
        source_url = coalesce(p_source_url, mc.source_url),
        raw = coalesce(mc.raw, '{}'::jsonb) || jsonb_build_object(
            'veredicto_v2', p_veredicto_v2,
            'cambio', v_cambio,
            'motivo_cambio', p_motivo_cambio,
            'metodo_version', 'V2',
            'revision_humana', jsonb_build_object(
                'reviewer', coalesce(nullif(p_reviewer, ''), 'controlador_humano'),
                'source_name', p_source_name,
                'source_url', p_source_url,
                'evidence_note', p_evidence_note,
                'reviewed_at', now()
            )
        )
    where mc.id = p_claim_id;

    insert into iae_human_claim_reviews(
        claim_id, report_id, model_name, claim_text, verdict_v1, veredicto_v2,
        cambio, motivo_cambio, reviewer, source_name, source_url, evidence_note, raw
    ) values (
        v_claim.id, v_claim.report_id, v_claim.model_name, v_claim.claim_text, v_claim.verdict, p_veredicto_v2,
        v_cambio, p_motivo_cambio, coalesce(nullif(p_reviewer, ''), 'controlador_humano'),
        p_source_name, p_source_url, p_evidence_note,
        jsonb_build_object('previous_veredicto_v2', v_claim.veredicto_v2, 'previous_motivo_cambio', v_claim.motivo_cambio)
    ) returning id into v_review_id;

    perform iae_refresh_v2_aggregates();

    return query select v_review_id, v_claim.id, v_claim.verdict, p_veredicto_v2, v_cambio;
end;
$$;

commit;
