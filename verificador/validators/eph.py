from __future__ import annotations

from verificador.data_sources import (
    EPH_LABOR_MARKET,
    EPH_SOURCE_NAME,
    EPH_SOURCE_URL,
)
from verificador.models import Claim, ValidationResult


NON_EQUIVALENT_EPH_METRICS = {"empleo_registrado"}


def _lower_ascii(text: str) -> str:
    return (
        (text or "")
        .lower()
        .replace("á", "a")
        .replace("é", "e")
        .replace("í", "i")
        .replace("ó", "o")
        .replace("ú", "u")
    )


def _informalidad_es_indicador_eph_equivalente(claim: Claim) -> bool:
    lower = _lower_ascii(claim.text)
    exact_terms = [
        "asalariados sin descuento jubilatorio",
        "asalariado sin descuento jubilatorio",
        "sin descuento jubilatorio",
        "empleo asalariado no registrado",
        "asalariados no registrados",
        "asalariado no registrado",
    ]
    broad_terms = [
        "informalidad laboral",
        "empleo informal",
        "trabajo informal",
        "poblacion ocupada",
        "trabajadores",
    ]
    if any(term in lower for term in exact_terms):
        return True
    if "asalariad" in lower and "descuento jubilatorio" in lower:
        return True
    if any(term in lower for term in broad_terms):
        return False
    return False


def _subocupacion_es_componente(claim: Claim) -> bool:
    """True si el claim habla de subocupacion demandante o no demandante (un componente),
    no de la subocupacion total que es la serie integrada."""
    lower = _lower_ascii(claim.text)
    total_terms = [
        "demandantes y no demandantes",
        "demandante y no demandante",
        "agrupa",
        "subocupacion total",
        "subocupacion horaria total",
    ]
    if any(term in lower for term in total_terms):
        return False
    component_terms = [
        "no demandante",
        "demandante",
        "demanda activa",
        "demandan mas horas",
        "buscan activamente",
        "busca activamente",
    ]
    return any(term in lower for term in component_terms)


class IndecEphLaborValidator:
    """Valida tasas laborales trimestrales de EPH para total de aglomerados."""

    def __init__(self, tolerance: float = 0.15) -> None:
        self.tolerance = tolerance

    def can_validate(self, claim: Claim) -> bool:
        return (
            claim.topic in {"laboral", "mercado_trabajo"}
            and claim.metric in (set(EPH_LABOR_MARKET) | NON_EQUIVALENT_EPH_METRICS)
            and bool(claim.period)
        )

    def validate(self, claim: Claim) -> ValidationResult:
        if claim.period and "-Q" not in claim.period:
            return ValidationResult(
                verdict="sin_dato",
                explanation=(
                    "El claim usa una referencia mensual, pero la EPH publica estas tasas laborales "
                    "como indicadores trimestrales. No corresponde verificarlo contra un mes aislado."
                ),
                source_name=EPH_SOURCE_NAME,
                source_url=EPH_SOURCE_URL,
                observed_value=claim.value,
                confidence=0.0,
                source_type="fuente-integrada-periodicidad-no-equivalente",
                sin_dato_tipo="periodicidad_no_equivalente",
                requires_human_review=True,
                diagnostic_tags=["periodicidad_no_equivalente"],
                review_priority=85,
            )

        if claim.metric == "tasa_informalidad" and not _informalidad_es_indicador_eph_equivalente(claim):
            return ValidationResult(
                verdict="sin_dato",
                explanation=(
                    "El claim habla de informalidad laboral en sentido amplio, pero la serie EPH integrada "
                    "corresponde a asalariados sin descuento jubilatorio. No se comparan automaticamente "
                    "indicadores con distinto universo o denominador."
                ),
                source_name=EPH_SOURCE_NAME,
                source_url=EPH_SOURCE_URL,
                observed_value=claim.value,
                confidence=0.0,
                source_type="fuente-integrada-indicador-no-equivalente",
                sin_dato_tipo="indicador_no_equivalente",
                requires_human_review=True,
                diagnostic_tags=["indicador_no_equivalente", "informalidad_denominador_ambiguo"],
                review_priority=90,
            )

        if claim.metric == "tasa_subocupacion" and _subocupacion_es_componente(claim):
            total = EPH_LABOR_MARKET.get("tasa_subocupacion", {}).get(claim.period or "")
            total_text = (
                f" Como referencia, la subocupacion total para {claim.period} es {total}%."
                if total is not None
                else ""
            )
            return ValidationResult(
                verdict="sin_dato",
                explanation=(
                    "El claim refiere a un componente de la subocupacion (demandante o no demandante), "
                    "pero la serie EPH integrada es la subocupacion total. No se compara automaticamente "
                    "un componente contra el total; queda para revision humana." + total_text
                ),
                source_name=EPH_SOURCE_NAME,
                source_url=EPH_SOURCE_URL,
                observed_value=claim.value,
                confidence=0.0,
                source_type="fuente-integrada-indicador-no-equivalente",
                sin_dato_tipo="indicador_no_equivalente",
                requires_human_review=True,
                diagnostic_tags=["indicador_no_equivalente", "subocupacion_componente_no_es_total"],
                review_priority=90,
            )

        if claim.metric in NON_EQUIVALENT_EPH_METRICS:
            return ValidationResult(
                verdict="sin_dato",
                explanation=(
                    "El claim refiere a empleo registrado, pero la serie EPH integrada "
                    "corresponde a tasa de empleo total. No son indicadores equivalentes; "
                    "no corresponde verificar ni refutar automaticamente contra ese valor."
                ),
                source_name=EPH_SOURCE_NAME,
                source_url=EPH_SOURCE_URL,
                observed_value=claim.value,
                confidence=0.0,
                source_type="fuente-integrada-indicador-no-equivalente",
                sin_dato_tipo="indicador_no_equivalente",
                requires_human_review=True,
                sensibilidad_valorativa="media",
                motivos_sensibilidad_valorativa=[
                    "El claim usa una categoria de registracion laboral no comparable con tasa de empleo EPH."
                ],
                diagnostic_tags=["indicador_no_equivalente", "empleo_registrado_no_es_tasa_empleo"],
                review_priority=90,
            )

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
                diagnostic_tags=["periodo_fuera_de_serie_local"],
                review_priority=50,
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
                diagnostic_tags=["claim_no_comparable"],
                review_priority=60,
            )

        expected = EPH_LABOR_MARKET[claim.metric][claim.period]
        diff = abs(float(claim.value) - expected)
        if diff <= self.tolerance:
            tags = ["indicador_periodo_valor_equivalentes"]
            tags.append("coincidencia_exacta" if diff == 0 else "coincidencia_dentro_tolerancia")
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
                diagnostic_tags=tags,
                review_priority=40 if claim.metric == "tasa_informalidad" else 0,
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
            diagnostic_tags=["error_numerico"],
            review_priority=100,
        )
