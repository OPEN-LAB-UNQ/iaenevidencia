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
            else:
                explanation = (
                    "No hay dato INDEC cargado para ese período en el dataset local; "
                    "requiere ampliar la fuente antes de marcarlo como verdadero o falso."
                )
            return ValidationResult(
                verdict="sin_dato",
                explanation=explanation,
                source_name=INDEC_SOURCE_NAME,
                source_url=INDEC_SOURCE_URL,
                observed_value=claim.value,
                tolerance=self.tolerance,
                confidence=0.0,
                source_type="verificado-contra-fuente",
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
            )

        delta = abs(claim.value - expected)
        if delta <= self.tolerance:
            verdict = "verificado"
            explanation = f"Coincide con INDEC para {claim.period}: {expected}%."
        else:
            verdict = "refutado"
            explanation = (
                f"No coincide con INDEC para {claim.period}: dijo {claim.value}% "
                f"y la fuente oficial marca {expected}%."
            )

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
        )
