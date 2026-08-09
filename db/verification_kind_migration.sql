-- Separa el TIPO de verificacion detras de cada veredicto.
-- Aditiva y reejecutable: no modifica verdict ni veredicto_v2,
-- solo agrega columnas derivadas. Ver verificador/verification_kind.py.

alter table iae_model_claims add column if not exists verificacion_tipo text;
alter table iae_model_claims add column if not exists source_type text;

create index if not exists idx_iae_model_claims_verificacion_tipo
    on iae_model_claims (verificacion_tipo);

comment on column iae_model_claims.verificacion_tipo is
    'numerico | nominal_normativo | nominal_fuente | sin_contraste. Solo numerico es evidencia numerica contra fuente oficial.';
