from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class ModelResponse:
    model_name: str
    run_index: int
    text: str
    raw: dict[str, Any] = field(default_factory=dict)


@dataclass
class Claim:
    text: str
    topic: str
    value: float | None = None
    unit: str | None = None
    period: str | None = None
    metric: str | None = None


@dataclass
class ValidationResult:
    verdict: str
    explanation: str
    source_name: str
    source_url: str
    expected_value: float | None = None
    observed_value: float | None = None
    tolerance: float | None = None
    confidence: float = 0.0
    source_type: str = "orientativo-generado-por-modelo"

    def claim_payload(self, claim: Claim) -> dict[str, Any]:
        return {
            "texto_claim": claim.text,
            "valor_modelo": claim.value,
            "valor_fuente_oficial": self.expected_value,
            "fuente": {
                "nombre": self.source_name,
                "url": self.source_url,
                "tipo": self.source_type,
            },
            "veredicto": self.verdict,
            "confianza": self.confidence,
            "explicacion": self.explanation,
        }
