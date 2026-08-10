from __future__ import annotations

from verificador.data_sources import (
    EPH_LABOR_MARKET,
    EPH_SOURCE_NAME,
    EPH_SOURCE_URL,
)
from verificador.models import Claim, ValidationResult


class IndecEphLaborValidator:
    """Valida tasas laborales trimestrales de EPH para total de aglomerados."""

    def __init__(self, tolerance: float = 0.15) -> None:
        self.tolerance = tolerance

    def can_validate(self, claim: Claim) -> bool:
        return (
            claim.topic in {"laboral", "mercado_trabajo"}
            and claim.metric in EPH_LABOR_MARKET
            and bool(claim.period)
        )

    def validate(self, claim: Claim) -> ValidationResult:
        if not claim.period or claim.period not in EPH_LABOR_MARKET.get(claim.metric or "", {}):
            return ValidationResult(
                verdict="sin_dato",
                explanation=(
                    "La tasa laboral requiere un periodo trimestral cargado en la serie EPH "
                    "para total de aglomerados urbanos."
                ),
                source_name=EPH_SOURCE_NAME,
                source_url=EPH_SOURCE_URL,
                observed_value=claim.value,
                confidence=0.0,
                source_type="fuente-integrada-sin-serie-local",
                sin_dato_tipo="periodo_fuera_de_serie_local",
                requires_human_review=True,
            )
        if claim.value is None:
            return ValidationResult(
                verdict="sin_dato",
                explanation="El claim no contiene un valor porcentual comparable contra EPH.",
                source_name=EPH_SOURCE_NAME,
                source_url=EPH_SOURCE_URL,
                observed_value=None,
                confidence=0.0,
                source_type="fuente-integrada-claim-no-comparable",
                sin_dato_tipo="claim_no_comparable",
                requires_human_review=True,
            )

        expected = EPH_LABOR_MARKET[claim.metric][claim.period]
        diff = abs(float(claim.value) - expected)
        if diff <= self.tolerance:
            return ValidationResult(
                verdict="verificado",
                explanation=(
                    f"Coincide con INDEC/EPH para {claim.period}: {expected}% "
                    "en total de aglomerados urbanos."
                ),
                source_name=EPH_SOURCE_NAME,
                source_url=EPH_SOURCE_URL,
                expected_value=expected,
                observed_value=claim.value,
                tolerance=self.tolerance,
                confidence=0.95,
                source_type="verificado-contra-fuente",
            )

        return ValidationResult(
            verdict="refutado",
            explanation=(
                f"No coincide con INDEC/EPH para {claim.period}: el valor oficial "
                f"es {expected}% en total de aglomerados urbanos."
            ),
            source_name=EPH_SOURCE_NAME,
            source_url=EPH_SOURCE_URL,
            expected_value=expected,
            observed_value=claim.value,
            tolerance=self.tolerance,
            confidence=0.9,
            source_type="verificado-contra-fuente",
        )
