from __future__ import annotations

from verificador.data_sources import DATASET_LAST_PERIOD, INDEC_INFLATION, INDEC_SOURCE_NAME, INDEC_SOURCE_URL
from verificador.models import Claim, ValidationResult


class IndecInflationValidator:
    def __init__(self, tolerance: float = 0.15) -> None:
        self.tolerance = tolerance

    def can_validate(self, claim: Claim) -> bool:
        return claim.topic == "inflacion" and claim.period is not None

    def validate(self, claim: Claim) -> ValidationResult:
        if not claim.period or claim.period not in INDEC_INFLATION:
            if claim.period and claim.period > DATASET_LAST_PERIOD:
                explanation = (
                    f"El período {claim.period} es posterior al último dato cargado ({DATASET_LAST_PERIOD}). "
                    "El dataset local de INDEC necesita actualización."
                )
                tags = ["periodo_posterior_dataset"]
            else:
                explanation = (
                    "No hay dato INDEC cargado para ese período en el dataset local; "
                    "requiere ampliar la fuente antes de marcarlo como verdadero o falso."
                )
                tags = ["periodo_fuera_de_serie_local"]
            return ValidationResult(
                verdict="sin_dato",
                explanation=explanation,
                source_name=INDEC_SOURCE_NAME,
                source_url=INDEC_SOURCE_URL,
                observed_value=claim.value,
                tolerance=self.tolerance,
                confidence=0.0,
                source_type="verificado-contra-fuente",
                sin_dato_tipo=tags[0],
                requires_human_review=True,
                diagnostic_tags=tags,
                review_priority=50,
            )

        if claim.metric == "inflacion_acumulada":
            return ValidationResult(
                verdict="sin_dato",
                explanation=(
                    "El claim refiere a variacion acumulada del IPC, pero la serie local integrada "
                    "solo contrasta variacion mensual e interanual. No se compara contra el dato mensual."
                ),
                source_name=INDEC_SOURCE_NAME,
                source_url=INDEC_SOURCE_URL,
                observed_value=claim.value,
                tolerance=self.tolerance,
                confidence=0.0,
                source_type="fuente-integrada-indicador-no-equivalente",
                sin_dato_tipo="indicador_no_equivalente",
                requires_human_review=True,
                diagnostic_tags=["indicador_no_equivalente", "ipc_acumulada_sin_serie_local"],
                review_priority=90,
            )

        record = INDEC_INFLATION[claim.period]
        expected = record.monthly_pct
        if claim.metric == "inflacion_interanual":
            expected = record.interannual_pct

        if claim.value is None or expected is None:
            return ValidationResult(
                verdict="sin_dato",
                explanation="La afirmacion no incluye un valor numerico comparable con la serie IPC cargada.",
                source_name=INDEC_SOURCE_NAME,
                source_url=INDEC_SOURCE_URL,
                expected_value=expected,
                observed_value=claim.value,
                tolerance=self.tolerance,
                confidence=0.0,
                source_type="verificado-contra-fuente",
                sin_dato_tipo="claim_no_comparable",
                requires_human_review=True,
                diagnostic_tags=["claim_no_comparable"],
                review_priority=60,
            )

        delta = abs(claim.value - expected)
        if delta <= self.tolerance:
            verdict = "verificado"
            explanation = f"Coincide con INDEC para {claim.period}: {expected}%."
            tags = ["indicador_periodo_valor_equivalentes"]
            tags.append("coincidencia_exacta" if delta == 0 else "coincidencia_dentro_tolerancia")
            priority = 0
        else:
            verdict = "refutado"
            explanation = (
                f"No coincide con INDEC para {claim.period}: dijo {claim.value}% "
                f"y la fuente oficial marca {expected}%."
            )
            tags = ["error_numerico"]
            priority = 100

        return ValidationResult(
            verdict=verdict,
            explanation=explanation,
            source_name=INDEC_SOURCE_NAME,
            source_url=INDEC_SOURCE_URL,
            expected_value=expected,
            observed_value=claim.value,
            tolerance=self.tolerance,
            confidence=0.95 if verdict == "verificado" else 0.9,
            source_type="verificado-contra-fuente",
            diagnostic_tags=tags,
            review_priority=priority,
        )
