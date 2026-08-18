from __future__ import annotations

from verificador.claim_quality import analyze_pre_validation, enrich_result
from verificador.models import Claim, ValidationResult

from .indec import IndecInflationValidator
from .eph import IndecEphLaborValidator
from .official_sources import (
    BcraValidator,
    BoletinOficialValidator,
    InfolegValidator,
    PublicSourceRouterValidator,
)


class OfficialSourceValidator:
    def __init__(self) -> None:
        self.validators = [
            IndecInflationValidator(),
            IndecEphLaborValidator(),
            InfolegValidator(),
            BoletinOficialValidator(),
            BcraValidator(),
            PublicSourceRouterValidator(),
        ]

    def can_validate(self, claim: Claim) -> bool:
        if analyze_pre_validation(claim) is not None:
            return True
        return any(validator.can_validate(claim) for validator in self.validators)

    def validate(self, claim: Claim) -> ValidationResult:
        preflight = analyze_pre_validation(claim)
        if preflight is not None:
            return enrich_result(claim, preflight)
        for validator in self.validators:
            if validator.can_validate(claim):
                return enrich_result(claim, validator.validate(claim))
        return enrich_result(
            claim,
            ValidationResult(
                verdict="sin_dato",
                explanation="No hay fuente oficial integrada para este tipo de claim.",
                source_name="sin fuente automatica",
                source_url="",
                observed_value=claim.value,
                confidence=0.0,
                source_type="orientativo-generado-por-modelo",
                sin_dato_tipo="sin_fuente_integrada",
                requires_human_review=True,
                diagnostic_tags=["sin_fuente_integrada"],
                review_priority=50,
            ),
        )
