select * from iae_v_presentation_summary;
select alert_id, topic, created_at, total_claims, verified_claims, unknown_claims, refuted_claims, verification_rate, delta_verified_claims, delta_unknown_claims
from iae_v_alert_evolution
where alert_id is not null
order by alert_id, created_at;
select * from iae_v_model_coverage order by model_name;
