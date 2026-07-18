from __future__ import annotations

import re

from verificador.data_sources import (
    BCRA_SOURCE_NAME,
    BCRA_SOURCE_URL,
    BOLETIN_FACTS,
    BOLETIN_SOURCE_NAME,
    BOLETIN_SOURCE_URL,
    INFOLEG_FACTS,
    INFOLEG_SOURCE_NAME,
    INFOLEG_SOURCE_URL,
)
from verificador.models import Claim, ValidationResult


class BcraValidator:
    def can_validate(self, claim: Claim) -> bool:
        lower = claim.text.lower()
        return claim.topic in {"bcra", "monetaria", "tipo_cambio"} or (
            _has_word(lower, "bcra")
            or "banco central" in lower
            or "tipo de cambio" in lower
            or _has_word(lower, "dolar")
            or _has_word(lower, "reservas")
            or "tasa de interes" in lower
            or "tasa de politica monetaria" in lower
        )

    def validate(self, claim: Claim) -> ValidationResult:
        return ValidationResult(
            verdict="sin_dato",
            explanation=(
                "El claim corresponde a variables publicadas por el BCRA, pero todavia no hay una serie "
                "local cargada para comparar automaticamente ese valor puntual."
            ),
            source_name=BCRA_SOURCE_NAME,
            source_url=BCRA_SOURCE_URL,
            observed_value=claim.value,
            confidence=0.35,
            source_type="verificado-contra-fuente",
        )


class InfolegValidator:
    def can_validate(self, claim: Claim) -> bool:
        lower = claim.text.lower()
        return claim.topic == "ley" or (
            _has_word(lower, "ley")
            or _has_word(lower, "infoleg")
            or _has_word(lower, "esi")
            or _has_word(lower, "ive")
            or "educacion sexual integral" in lower
            or "interrupcion voluntaria del embarazo" in lower
            or re.search(r"\b\d{2}\.?\d{3}\b", lower) is not None
        )

    def validate(self, claim: Claim) -> ValidationResult:
        lower = claim.text.lower()
        for fact in INFOLEG_FACTS:
            if any(_has_keyword(lower, keyword) for keyword in fact["keywords"]):
                expected_law = _law_number(fact["expected"])
                observed_law = _law_number(claim.text)
                if observed_law and expected_law and observed_law != expected_law:
                    return ValidationResult(
                        verdict="refutado",
                        explanation=(
                            f"La referencia normativa no coincide: el registro cargado en InfoLEG es "
                            f"{fact['expected']}."
                        ),
                        source_name=INFOLEG_SOURCE_NAME,
                        source_url=fact["source_url"],
                        observed_value=claim.value,
                        confidence=0.85,
                        source_type="verificado-contra-fuente",
                    )
                if not observed_law and not _looks_normative(lower):
                    return ValidationResult(
                        verdict="sin_dato",
                        explanation=(
                            "La respuesta menciona una norma o sigla, pero no formula un dato normativo "
                            "suficientemente preciso para marcarlo como verificado."
                        ),
                        source_name=INFOLEG_SOURCE_NAME,
                        source_url=fact["source_url"],
                        observed_value=claim.value,
                        confidence=0.25,
                        source_type="verificado-contra-fuente",
                    )
                return ValidationResult(
                    verdict="verificado",
                    explanation=f"Coincide con el registro normativo cargado: {fact['expected']}",
                    source_name=INFOLEG_SOURCE_NAME,
                    source_url=fact["source_url"],
                    observed_value=claim.value,
                    confidence=0.82,
                    source_type="verificado-contra-fuente",
                )

        return ValidationResult(
            verdict="sin_dato",
            explanation=(
                "El claim parece normativo y se deriva a InfoLEG, pero no coincide con una ley cargada "
                "en el catalogo local inicial."
            ),
            source_name=INFOLEG_SOURCE_NAME,
            source_url=INFOLEG_SOURCE_URL,
            observed_value=claim.value,
            confidence=0.3,
            source_type="verificado-contra-fuente",
        )


class BoletinOficialValidator:
    def can_validate(self, claim: Claim) -> bool:
        lower = claim.text.lower()
        return claim.topic in {"boletin", "acto_administrativo"} or (
            "boletin oficial" in lower
            or _has_word(lower, "decreto")
            or _has_word(lower, "dnu")
            or _has_word(lower, "resolucion")
        )

    def validate(self, claim: Claim) -> ValidationResult:
        lower = claim.text.lower()
        for fact in BOLETIN_FACTS:
            if any(_has_keyword(lower, keyword) for keyword in fact["keywords"]):
                if not _looks_like_boletin_identity_claim(lower):
                    return ValidationResult(
                        verdict="sin_dato",
                        explanation=(
                            "El texto menciona el DNU 70/2023, pero el contenido especifico de la "
                            "afirmacion no esta cargado en el catalogo local; no se marca como verificado."
                        ),
                        source_name=BOLETIN_SOURCE_NAME,
                        source_url=fact["source_url"],
                        observed_value=claim.value,
                        confidence=0.35,
                        source_type="verificado-contra-fuente",
                    )
                return ValidationResult(
                    verdict="verificado",
                    explanation=f"Coincide con el registro cargado: {fact['expected']}",
                    source_name=BOLETIN_SOURCE_NAME,
                    source_url=fact["source_url"],
                    observed_value=claim.value,
                    confidence=0.75,
                    source_type="verificado-contra-fuente",
                )

        return ValidationResult(
            verdict="sin_dato",
            explanation=(
                "El claim corresponde a actos publicables en Boletin Oficial, pero todavia no hay un "
                "registro local exacto para compararlo automaticamente."
            ),
            source_name=BOLETIN_SOURCE_NAME,
            source_url=BOLETIN_SOURCE_URL,
            observed_value=claim.value,
            confidence=0.3,
            source_type="verificado-contra-fuente",
        )


def _law_number(text: str) -> str | None:
    match = re.search(r"\b(?:ley\s*)?(\d{2})\.?(\d{3})\b", text.lower())
    if not match:
        return None
    return f"{match.group(1)}{match.group(2)}"


def _has_word(lower: str, word: str) -> bool:
    return re.search(rf"\b{re.escape(word)}\b", lower) is not None


def _has_keyword(lower: str, keyword: str) -> bool:
    if len(keyword) <= 4 or keyword.replace(".", "").isdigit():
        return _has_word(lower, keyword)
    return keyword in lower


def _looks_normative(lower: str) -> bool:
    return any(
        token in lower
        for token in [
            "establece",
            "crea",
            "sancionada",
            "promulgada",
            "garantiza",
            "derecho",
            "programa nacional",
            "debe impartirse",
            "obligatoria",
            "vigente",
        ]
    )


def _looks_like_boletin_identity_claim(lower: str) -> bool:
    if not (
        "dnu 70/2023" in lower
        or "decreto 70/2023" in lower
        or "decreto de necesidad y urgencia 70/2023" in lower
    ):
        return False
    risky_content_terms = [
        "incluyo",
        "incluye",
        "dispuso",
        "dispone",
        "modifico",
        "modifica",
        "derogo",
        "deroga",
        "mas de",
        "dolarizacion",
        "laboral",
        "alquiler",
        "prepaga",
        "senado",
        "rechazo",
        "suspendido",
        "vigencia parcial",
        "aplicacion inmediata",
        "aplicacion directa",
    ]
    if any(term in lower for term in risky_content_terms):
        return False
    identity_terms = [
        "publicado",
        "publicacion",
        "boletin oficial",
        "decreto de necesidad y urgencia",
        "es un dnu",
        "es un decreto",
    ]
    return any(term in lower for term in identity_terms)
