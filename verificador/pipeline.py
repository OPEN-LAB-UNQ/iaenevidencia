from __future__ import annotations

import asyncio
from typing import Any

from .audit import AuditLogger
from .db import Store
from .extractor import ClaimExtractor
from .models import Claim, ModelResponse, ValidationResult
from .providers.base import ModelProvider
from .validators import OfficialSourceValidator


async def run_question(
    question: str,
    providers: list[ModelProvider],
    runs: int,
    store: Store,
    extractor: ClaimExtractor,
    audit: AuditLogger,
) -> tuple[int, list[dict[str, Any]]]:
    question_id = store.create_question(question)
    audit.write("question.created", {"question_id": question_id, "question": question})

    tasks = [
        provider.ask(question, run_index)
        for provider in providers
        for run_index in range(1, runs + 1)
    ]
    responses = await asyncio.gather(*tasks, return_exceptions=True)

    validator = OfficialSourceValidator()
    report_rows: list[dict[str, Any]] = []
    for item in responses:
        if isinstance(item, Exception):
            audit.write("model.error", {"error": repr(item)})
            continue
        response: ModelResponse = item
        response_id = store.add_response(question_id, response)
        audit.write(
            "model.response",
            {
                "question_id": question_id,
                "response_id": response_id,
                "model_name": response.model_name,
                "run_index": response.run_index,
            },
        )

        claims = await extractor.extract(response.text)
        if not claims:
            claims = [
                Claim(
                    text="No se extrajeron claims verificables automaticamente.",
                    topic="otro",
                )
            ]

        for claim in claims:
            claim_id = store.add_claim(response_id, claim)
            if validator.can_validate(claim):
                result = validator.validate(claim)
            else:
                result = ValidationResult(
                    verdict="sin_dato",
                    explanation="No hay validador con fuente oficial para este tipo de claim; esta lectura es orientativa.",
                    source_name="sin fuente automatica",
                    source_url="",
                    observed_value=claim.value,
                    confidence=0.0,
                    source_type="orientativo-generado-por-modelo",
                )
            store.add_validation(claim_id, result)
            audit.write(
                "claim.validated",
                {
                    "question_id": question_id,
                    "response_id": response_id,
                    "claim_id": claim_id,
                    "claim": claim.__dict__,
                    "validation": result.__dict__,
                },
            )
            report_rows.append(
                {
                    "model_name": response.model_name,
                    "run_index": response.run_index,
                    "response_text": response.text,
                    "claim_text": claim.text,
                    "topic": claim.topic,
                    "value": claim.value,
                    "unit": claim.unit,
                    "period": claim.period,
                    "metric": claim.metric,
                    "verdict": result.verdict,
                    "explanation": result.explanation,
                    "source_name": result.source_name,
                    "source_url": result.source_url,
                    "source_type": result.source_type,
                    "confidence": result.confidence,
                    "claim_payload": result.claim_payload(claim),
                }
            )
    return question_id, report_rows
