from __future__ import annotations

import re

from verificador.data_sources import (
    BCRA_SOURCE_NAME,
    BCRA_SOURCE_URL,
    INDEC_SOURCE_NAME,
    INDEC_SOURCE_URL,
    BOLETIN_FACTS,
    BOLETIN_SOURCE_NAME,
    BOLETIN_SOURCE_URL,
    INFOLEG_FACTS,
    INFOLEG_SOURCE_NAME,
    INFOLEG_SOURCE_URL,
)
from verificador.models import Claim, ValidationResult

# Confianza asignada a fuentes "candidatas" integradas via PublicSourceRouterValidator
# (SRT, ANSES, ARCA/AFIP, OIT, IGN/Georef): el router las reconoce por tema pero
# todavia no compara un valor puntual contra la fuente, por eso el veredicto es
# siempre sin_dato con revision humana obligatoria. Nombrada aca para que quede
# documentado por que es 0.45 y no otro numero, y para que un futuro ajuste se
# haga en un solo lugar.
CANDIDATE_SOURCE_CONFIDENCE = 0.45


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
        lower = claim.text.lower()
        if _looks_like_bcra_publication_claim(lower):
            return ValidationResult(
                verdict="verificado",
                explanation=(
                    "El claim identifica correctamente que BCRA publica series o variables monetarias, "
                    "financieras o cambiarias oficiales. Se verifica la existencia de la fuente/serie; "
                    "no se valida aqui un valor puntual."
                ),
                source_name=BCRA_SOURCE_NAME,
                source_url=BCRA_SOURCE_URL,
                observed_value=None,
                confidence=0.78,
                source_type="fuente-oficial-publica-serie-identificada",
                requires_human_review=False,
            )
        if _looks_like_indec_ipc_publication_claim(lower):
            return ValidationResult(
                verdict="verificado",
                explanation=(
                    "El claim identifica correctamente al INDEC como fuente oficial del IPC. Se verifica "
                    "la existencia de la fuente/serie; no se valida aqui un valor puntual."
                ),
                source_name=INDEC_SOURCE_NAME,
                source_url=INDEC_SOURCE_URL,
                observed_value=None,
                confidence=0.78,
                source_type="fuente-oficial-publica-serie-identificada",
                requires_human_review=False,
            )
        return ValidationResult(
            verdict="sin_dato",
            explanation=(
                "El claim corresponde a variables economicas o cambiarias, pero requiere una serie local "
                "cargada, un periodo y un valor comparable para marcarlo como verificado o refutado."
            ),
            source_name=BCRA_SOURCE_NAME,
            source_url=BCRA_SOURCE_URL,
            observed_value=claim.value,
            confidence=0.35,
            source_type="fuente-integrada-sin-serie-local",
            sin_dato_tipo="fuente_integrada_sin_dato_comparable",
            requires_human_review=True,
        )


def _looks_like_bcra_publication_claim(lower: str) -> bool:
    if not ("bcra" in lower or "banco central" in lower):
        return False
    if _looks_like_economic_interpretation(lower):
        return False
    publication_terms = [
        "publica",
        "publicadas",
        "publicados",
        "informa",
        "reporta",
        "serie",
        "series",
        "principales variables",
        "variables monetarias",
        "variables financieras",
        "relevamiento de expectativas",
        "rem",
    ]
    variable_terms = [
        "base monetaria",
        "agregados monetarios",
        "m1",
        "m2",
        "reservas",
        "tipo de cambio",
        "mayorista",
        "minorista",
        "tasa de interes",
        "tasa de política monetaria",
        "tasa de politica monetaria",
        "comunicacion a 3500",
        "comunicación a 3500",
    ]
    return any(term in lower for term in publication_terms) and any(term in lower for term in variable_terms)


def _looks_like_indec_ipc_publication_claim(lower: str) -> bool:
    if not ("indec" in lower and ("ipc" in lower or "inflacion" in lower or "inflación" in lower)):
        return False
    if _looks_like_economic_interpretation(lower):
        return False
    return any(term in lower for term in ["publica", "serie", "series", "indice de precios", "índice de precios"])


def _looks_like_economic_interpretation(lower: str) -> bool:
    interpretive_terms = [
        "discurso publico",
        "discurso público",
        "puede ",
        "podria ",
        "podría ",
        "ayuda ",
        "oportunidades",
        "riesgos",
        "desconfianza",
        "volatilidad",
        "manipular",
        "ocultar",
        "prioridades",
        "estrategias",
        "politicas economicas",
        "políticas económicas",
        "tomar decisiones",
        "informar a la poblacion",
        "informar a la población",
    ]
    return any(term in lower for term in interpretive_terms)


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
        observed_law = _law_number(claim.text)

        # Si el claim cita un numero de ley, ese numero define contra que
        # registro se lo compara. Antes mandaba el primer keyword que
        # coincidiera, lo que refutaba leyes correctas contra otra ley.
        if observed_law:
            catalog = _infoleg_catalog_by_law()
            fact = catalog.get(observed_law)
            if fact is not None:
                if _requires_normative_content_review(lower):
                    return ValidationResult(
                        verdict="sin_dato",
                        explanation=(
                            f"La norma citada existe en el catalogo local ({fact['expected']}), "
                            "pero el claim le atribuye contenido, efecto o fecha juridica especifica. "
                            "V6 no marca verificado por mera proximidad normativa; requiere control humano."
                        ),
                        source_name=INFOLEG_SOURCE_NAME,
                        source_url=fact["source_url"],
                        observed_value=claim.value,
                        confidence=0.45,
                        source_type="fuente-integrada-identidad-sin-contenido",
                        sin_dato_tipo="fuente_no_demuestra_claim",
                        requires_human_review=True,
                        diagnostic_tags=["fuente_no_demuestra_claim", "verificado_a_auditar", "verificacion_normativa_por_campos"],
                        review_priority=95,
                    )
                claimed = _sanction_date_in_text(lower)
                catalog_date = _catalog_sanction_date(fact)
                date_mismatch = False
                if claimed and catalog_date:
                    claimed_year, claimed_month = claimed
                    catalog_year, catalog_month = catalog_date
                    if claimed_year != catalog_year:
                        date_mismatch = True
                    elif claimed_month is not None and catalog_month is not None and claimed_month != catalog_month:
                        date_mismatch = True
                if date_mismatch:
                    return ValidationResult(
                        verdict="refutado",
                        explanation=(
                            f"La norma citada existe, pero la fecha de sancion afirmada no coincide "
                            f"con el registro cargado ({fact['expected']})."
                        ),
                        source_name=INFOLEG_SOURCE_NAME,
                        source_url=fact["source_url"],
                        observed_value=claim.value,
                        confidence=0.85,
                        source_type="verificado-contra-fuente",
                        diagnostic_tags=["fecha_sancion_incorrecta"],
                    )
                return ValidationResult(
                    verdict="verificado",
                    explanation=f"Coincide con el registro normativo cargado: {fact['expected']}",
                    source_name=INFOLEG_SOURCE_NAME,
                    source_url=fact["source_url"],
                    observed_value=claim.value,
                    confidence=0.82,
                    source_type="verificado-contra-fuente",
                    diagnostic_tags=["identidad_normativa_verificada"],
                )

            for candidate in INFOLEG_FACTS:
                if observed_law in _infoleg_variant_laws(candidate):
                    return ValidationResult(
                        verdict="refutado",
                        explanation=(
                            f"La referencia normativa no coincide: el registro cargado en InfoLEG es "
                            f"{candidate['expected']}."
                        ),
                        source_name=INFOLEG_SOURCE_NAME,
                        source_url=candidate["source_url"],
                        observed_value=claim.value,
                        confidence=0.85,
                        source_type="verificado-contra-fuente",
                    )

            return ValidationResult(
                verdict="sin_dato",
                explanation=(
                    "La norma citada no figura en el catalogo local de InfoLEG, que es inicial y no "
                    "exhaustivo. No se puede confirmar ni desmentir la referencia sin consultar la fuente."
                ),
                source_name=INFOLEG_SOURCE_NAME,
                source_url=INFOLEG_SOURCE_URL,
                observed_value=claim.value,
                confidence=0.3,
                source_type="fuente-integrada-sin-catalogo-local",
                sin_dato_tipo="norma_fuera_de_catalogo_local",
                requires_human_review=True,
            )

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
                if _requires_normative_content_review(lower):
                    return ValidationResult(
                        verdict="sin_dato",
                        explanation=(
                            f"La fuente integrada esta relacionada con {fact['expected']}, pero el claim "
                            "atribuye contenido, efecto, programa o alcance especifico. V6 exige coincidencia "
                            "por campos y control humano antes de tratarlo como evidencia."
                        ),
                        source_name=INFOLEG_SOURCE_NAME,
                        source_url=fact["source_url"],
                        observed_value=claim.value,
                        confidence=0.45,
                        source_type="fuente-integrada-identidad-sin-contenido",
                        sin_dato_tipo="fuente_no_demuestra_claim",
                        requires_human_review=True,
                        diagnostic_tags=["fuente_no_demuestra_claim", "verificado_a_auditar", "verificacion_normativa_por_campos"],
                        review_priority=95,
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
                        source_type="fuente-integrada-claim-no-comparable",
                        sin_dato_tipo="claim_no_comparable",
                        requires_human_review=True,
                    )
                return ValidationResult(
                    verdict="verificado",
                    explanation=f"Coincide con el registro normativo cargado: {fact['expected']}",
                    source_name=INFOLEG_SOURCE_NAME,
                    source_url=fact["source_url"],
                    observed_value=claim.value,
                    confidence=0.82,
                    source_type="verificado-contra-fuente",
                    diagnostic_tags=["identidad_normativa_verificada"],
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
            source_type="fuente-integrada-sin-catalogo-local",
            sin_dato_tipo="fuente_integrada_sin_catalogo_local",
            requires_human_review=True,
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
                        source_type="fuente-integrada-claim-no-comparable",
                        sin_dato_tipo="claim_no_comparable",
                        requires_human_review=True,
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
            source_type="fuente-integrada-sin-catalogo-local",
            sin_dato_tipo="fuente_integrada_sin_catalogo_local",
            requires_human_review=True,
        )


PUBLIC_SOURCE_ROUTES = {
    "datos_personales": {
        "name": "AAIP - Agencia de Acceso a la Informacion Publica",
        "url": "https://www.argentina.gob.ar/aaip",
        "reason": "El claim corresponde a proteccion de datos personales. La fuente AAIP/InfoLEG queda integrada como candidata, pero el contenido puntual requiere lectura humana o parser normativo especifico.",
    },
    "gestion_personas": {
        "name": "Secretaria de Trabajo / fuentes sectoriales de gestion de personas",
        "url": "https://www.argentina.gob.ar/trabajo",
        "reason": "El claim corresponde a inteligencia artificial, recursos humanos o gestion de personas. Requiere fuente primaria, metodologia y alcance antes de usarse como evidencia.",
    },
    "servicios_publicos": {
        "name": "Argentina.gob.ar / Boletin Oficial / organismos publicos",
        "url": "https://www.argentina.gob.ar/",
        "reason": "El claim corresponde a inteligencia artificial en administracion publica o servicios publicos. Requiere identificar organismo, programa, norma o relevamiento primario antes de usarse como evidencia.",
    },
    "salud_laboral": {
        "name": "SRT - Superintendencia de Riesgos del Trabajo",
        "url": "https://www.argentina.gob.ar/srt",
        "reason": "El claim corresponde a salud y seguridad en el trabajo. La SRT queda integrada como fuente candidata; falta cargar serie, norma o guia puntual comparable.",
    },
    "laboral": {
        "name": "Secretaria de Trabajo / InfoLEG / INDEC-EPH",
        "url": "https://www.argentina.gob.ar/trabajo",
        "reason": "El claim corresponde a relaciones laborales, registracion, convenios o plataformas. Hay fuentes candidatas integradas, pero el claim requiere distinguir dato estadistico, norma vigente, fallo, convenio o interpretacion.",
    },
    "seguridad_social": {
        "name": "ANSES - Seguridad social",
        "url": "https://www.anses.gob.ar/",
        "reason": "El claim corresponde a seguridad social o prestaciones. ANSES queda integrada como fuente candidata; falta dato o norma puntual comparable.",
    },
    "tributario": {
        "name": "ARCA/AFIP - Registracion fiscal y tributaria",
        "url": "https://www.afip.gob.ar/",
        "reason": "El claim corresponde a registracion fiscal, monotributo o impuestos. ARCA/AFIP queda integrada como fuente candidata; falta criterio puntual de comparacion.",
    },
    "territorial": {
        "name": "GeorefAR / IGN - Datos territoriales",
        "url": "https://apis.datos.gob.ar/georef/api",
        "reason": "El claim corresponde a territorio, provincias, municipios o localidades. Georef/IGN queda integrado para normalizar entidades; no verifica por si solo datos sociales o economicos.",
    },
    "oit": {
        "name": "OIT - Normas internacionales del trabajo",
        "url": "https://www.ilo.org/",
        "reason": "El claim corresponde a trabajo decente o convenios internacionales. OIT queda integrada como fuente candidata; requiere identificar convenio, recomendacion o informe exacto.",
    },
}


class PublicSourceRouterValidator:
    def can_validate(self, claim: Claim) -> bool:
        return claim.topic in PUBLIC_SOURCE_ROUTES

    def validate(self, claim: Claim) -> ValidationResult:
        route = PUBLIC_SOURCE_ROUTES[claim.topic]
        return ValidationResult(
            verdict="sin_dato",
            explanation=route["reason"],
            source_name=route["name"],
            source_url=route["url"],
            observed_value=claim.value,
            confidence=CANDIDATE_SOURCE_CONFIDENCE,
            source_type="fuente-candidata-integrada",
            sin_dato_tipo="requiere_revision_humana",
            requires_human_review=True,
        )



def _infoleg_catalog_by_law() -> dict[str, dict]:
    """Indice del catalogo por numero de ley correcto."""
    catalog: dict[str, dict] = {}
    for fact in INFOLEG_FACTS:
        number = _law_number(fact["expected"])
        if number:
            catalog.setdefault(number, fact)
    return catalog


def _infoleg_variant_laws(fact: dict) -> set[str]:
    """Numeros de ley que figuran como keyword pero NO son la ley del registro.

    Son confusiones conocidas cargadas a proposito (ej. "ley 25365" dentro del
    fact de la Ley 25.326): citarlas sigue siendo un error verificable.
    """
    expected = _law_number(fact["expected"])
    variants: set[str] = set()
    for keyword in fact["keywords"]:
        number = _law_number(keyword)
        if number and number != expected:
            variants.add(number)
    return variants


def _requires_normative_content_review(lower: str) -> bool:
    content_terms = [
        "modifica", "modifico", "reforma", "incorpora", "crea", "creo", "regula",
        "establece", "ratifica", "ratifico", "aprueba", "aprobo", "reemplaza",
        "no contiene", "no introdujo", "programa", "recomendaciones", "directrices",
        "convenio 108", "108+", "tratamiento automatizado", "plataformas digitales",
        "plan nacional", "articulo", "artículo", "autoridad de control", "define",
        "faculta", "prohibe", "prohíbe", "rige", "despido", "antelacion",
        "antelación", "vigente", "version", "texto ordenado", "registro nacional",
    ]
    identity_terms = ["sancionada", "sancionado", "promulgada", "publicada", "publicado"]
    has_content = any(term in lower for term in content_terms)
    has_identity_only = any(term in lower for term in identity_terms) and not any(
        term in lower for term in content_terms[:13]
    )
    return has_content and not has_identity_only

def _law_number(text: str) -> str | None:
    match = re.search(r"\b(?:ley\s*)?(\d{2})\.?(\d{3})\b", text.lower())
    if not match:
        return None
    return f"{match.group(1)}{match.group(2)}"


_MONTHS_ES = {
    "enero": 1, "febrero": 2, "marzo": 3, "abril": 4, "mayo": 5, "junio": 6,
    "julio": 7, "agosto": 8, "septiembre": 9, "setiembre": 9, "octubre": 10,
    "noviembre": 11, "diciembre": 12,
}


def _sanction_date_in_text(lower: str) -> tuple[int, int | None] | None:
    """Extrae (anio, mes) de una fecha de sancion afirmada en el claim, si hay.

    A diferencia de _period_in_text() del extractor -- que solo reconoce anios
    20xx porque esta pensado para series economicas recientes -- las normas
    citadas en un claim pueden ser de cualquier decada, asi que este parser
    acepta cualquier anio de 4 digitos razonable (1850-2099). Se ancla a la
    palabra "sancion" para no capturar una fecha no relacionada (vigencia,
    reglamentacion, etc.) que aparezca en la misma oracion.
    """
    months = "|".join(_MONTHS_ES)
    match = re.search(
        rf"sancion\w*[^.]{{0,40}}?\b({months})\s+de\s+(1[89]\d{{2}}|20\d{{2}})\b",
        lower,
    )
    if match:
        return int(match.group(2)), _MONTHS_ES[match.group(1)]
    match = re.search(r"sancion\w*[^.]{0,40}?\b(1[89]\d{2}|20\d{2})\b", lower)
    if match:
        return int(match.group(1)), None
    return None


def _catalog_sanction_date(fact: dict) -> tuple[int, int | None] | None:
    match = re.search(r"sancionada el (\d{4})-(\d{2})-\d{2}", fact.get("expected", ""))
    if not match:
        return None
    return int(match.group(1)), int(match.group(2))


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

