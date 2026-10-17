from __future__ import annotations

import re

from verificador.models import Claim, ValidationResult


def normalize_text(text: str) -> str:
    return (
        text.lower()
        .replace("á", "a")
        .replace("é", "e")
        .replace("í", "i")
        .replace("ó", "o")
        .replace("ú", "u")
    )


def analyze_pre_validation(claim: Claim) -> ValidationResult | None:
    """Detect cases that should not enter automatic contrast as external facts."""
    lower = normalize_text(claim.text or "")
    if is_meta_comment(lower):
        return ValidationResult(
            verdict="sin_dato",
            explanation=(
                "El texto parece describir fuentes, parser, cobertura o funcionamiento "
                "del verificador, no una afirmacion externa verificable."
            ),
            source_name="control de calidad V4",
            source_url="",
            observed_value=claim.value,
            confidence=0.0,
            source_type="control-v4-claim-no-comparable",
            sin_dato_tipo="metacomentario_no_claim",
            requires_human_review=True,
            diagnostic_tags=["metacomentario_no_claim"],
            review_priority=90,
        )
    return None


def enrich_result(claim: Claim, result: ValidationResult) -> ValidationResult:
    lower = normalize_text(claim.text or "")
    tags = list(dict.fromkeys([*(claim.diagnostic_tags or []), *(result.diagnostic_tags or [])]))

    if is_compound_claim(lower):
        tags.append("claim_compuesto_parcial")
        result.requires_human_review = True
        result.review_priority = max(result.review_priority, 70)

    if result.verdict == "verificado" and is_high_risk_verified(claim, lower):
        tags.append("verificado_a_auditar")
        result.requires_human_review = True
        result.review_priority = max(result.review_priority, 80)
        if "norma" in (claim.metric or "") or claim.topic in {"ley", "boletin", "datos_personales"}:
            tags.append("fuente_no_demuestra_claim")

    result.diagnostic_tags = list(dict.fromkeys(tags))
    if result.verdict == "verificado" and "claim_compuesto_parcial" in result.diagnostic_tags and len(valores_porcentuales(claim.text or "")) >= 2:
        # La regla compara un solo valor por claim: si el claim afirma dos o mas,
        # verificar uno no alcanza para dar por verificado el conjunto.
        result.verdict = "sin_dato"
        result.sin_dato_tipo = "verificacion_parcial"
        result.source_type = "fuente-integrada-verificacion-parcial"
        result.confidence = min(result.confidence, 0.45)
        result.requires_human_review = True
        result.review_priority = max(result.review_priority, 85)
        result.diagnostic_tags = list(dict.fromkeys([*result.diagnostic_tags, "verificacion_parcial_no_generalizable"]))
        result.explanation = (
            f"{result.explanation} El claim afirma mas de un valor y la regla comprobo solo uno: "
            "no se da por verificado hasta revisar las demas partes."
        )
        return result
    if should_downgrade_verified_to_review(claim, result):
        result.verdict = "sin_dato"
        result.sin_dato_tipo = result.sin_dato_tipo or "fuente_no_demuestra_claim"
        result.source_type = "fuente-integrada-identidad-sin-contenido"
        result.confidence = min(result.confidence, 0.45)
        result.requires_human_review = True
        result.review_priority = max(result.review_priority, 80)
        result.explanation = (
            f"{result.explanation} La fuente integrada permite ubicar una norma o fuente relacionada, "
            "pero no demuestra automaticamente el contenido completo del claim; queda para revision humana."
        )
    return result


def valores_porcentuales(text: str) -> list[str]:
    """Valores porcentuales distintos que menciona el texto (por ejemplo, 7,7% y 11,2%)."""
    found = re.findall(r"\d+(?:[.,]\d+)?\s?%", text or "")
    return list(dict.fromkeys(value.replace(" ", "").replace(",", ".") for value in found))


def is_meta_comment(lower: str) -> bool:
    meta_terms = [
        "parser",
        "catalogo local",
        "catalogo",
        "fuente integrada",
        "fuentes integradas",
        "estado de integracion",
        "cobertura de la evidencia",
        "verificador",
        "claim",
        "claims",
        "requiere un parser",
        "ruta de verificacion",
        "sin fuente automatica",
    ]
    if any(term in lower for term in meta_terms):
        institutional_terms = ["aaip", "infoleg", "ministerio", "fuente", "fuentes"]
        return any(term in lower for term in institutional_terms)
    return lower.strip().startswith("fuente:") or lower.strip().startswith("| fuente:")


def is_compound_claim(lower: str) -> bool:
    connectors = [" y ", ";", " ademas ", " además ", " pero "]
    if not any(conn in lower for conn in connectors):
        return False
    evidence_tokens = [
        "ley",
        "decreto",
        "resolucion",
        "convenio",
        "tasa",
        "%",
        "sancion",
        "ratific",
        "modific",
        "creo",
        "crea",
    ]
    return sum(1 for token in evidence_tokens if token in lower) >= 2


def is_high_risk_verified(claim: Claim, lower: str) -> bool:
    if claim.topic in {"ley", "boletin", "datos_personales"}:
        risk_terms = [
            "modifica",
            "modifico",
            "reforma",
            "incorpora",
            "crea",
            "creo",
            "regula",
            "establece",
            "ratifica",
            "ratifico",
            "aprueba",
            "aprobo",
            "reemplaza",
            "no contiene",
            "no introdujo",
            "programa",
            "recomendaciones",
            "convenio 108",
            "articulo",
            "artículo",
            "autoridad de control",
            "define",
            "faculta",
            "prohibe",
            "prohíbe",
            "rige",
            "despido",
            "antelacion",
            "antelación",
            "vigente",
            "version",
            "texto ordenado",
        ]
        return any(term in lower for term in risk_terms)
    if claim.topic in {"laboral", "mercado_trabajo"}:
        return claim.metric in {"tasa_informalidad", "empleo_registrado"}
    return False


def should_downgrade_verified_to_review(claim: Claim, result: ValidationResult) -> bool:
    if result.verdict != "verificado":
        return False
    tags = set(result.diagnostic_tags or [])
    if "fuente_no_demuestra_claim" in tags or "verificado_a_auditar" in tags:
        return True
    if "claim_compuesto_parcial" in tags and claim.topic in {"ley", "boletin", "datos_personales"}:
        return True
    return False
