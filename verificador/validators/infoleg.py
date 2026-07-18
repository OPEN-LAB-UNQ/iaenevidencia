from __future__ import annotations

import logging
import re

import aiohttp

from verificador.models import Claim, ValidationResult

logger = logging.getLogger(__name__)

INFOLEG_SOURCE_NAME = "InfoLEG - Información Legislativa y Documental"
INFOLEG_SOURCE_URL = "http://servicios.infoleg.gob.ar/infolegInternet/verNorma.do"
INFOLEG_SEARCH_URL = "http://servicios.infoleg.gob.ar/infolegInternet/buscar.do"

# Leyes con número de normativa InfoLEG conocido para búsqueda directa
_KNOWN_LAWS: dict[str, dict] = {
    "ley 26150": {"id": "123389", "nombre": "Ley de Educación Sexual Integral"},
    "ley 26529": {"id": "160432", "nombre": "Derechos del Paciente"},
    "ley 25326": {"id": "64790",  "nombre": "Protección de Datos Personales"},
    "ley 27078": {"id": "235975", "nombre": "Argentina Digital"},
    "ley 26944": {"id": "250522", "nombre": "Responsabilidad del Estado"},
    "ley 24240": {"id": "16762",  "nombre": "Defensa del Consumidor"},
    "ley 26061": {"id": "110778", "nombre": "Protección Integral de Niñas, Niños y Adolescentes"},
    "ley 25871": {"id": "92404",  "nombre": "Ley de Migraciones"},
}


def _normalize_law_ref(text: str) -> str | None:
    m = re.search(r"ley\s+(\d{4,6})", text.lower())
    if m:
        return f"ley {m.group(1)}"
    return None


class InfoLEGValidator:
    def can_validate(self, claim: Claim) -> bool:
        return claim.topic == "ley" and claim.text is not None

    async def validate_async(self, claim: Claim) -> ValidationResult:
        ref = _normalize_law_ref(claim.text or "")
        if not ref:
            return self._sin_dato("No se identificó un número de ley en el claim.")

        known = _KNOWN_LAWS.get(ref)
        if known:
            url = f"{INFOLEG_SOURCE_URL}?id={known['id']}"
            try:
                async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=8)) as session:
                    async with session.get(url, ssl=False) as resp:
                        exists = resp.status == 200
            except Exception:
                exists = False

            if exists:
                return ValidationResult(
                    verdict="verificado",
                    explanation=f"{ref.upper()} existe en InfoLEG: {known['nombre']}. Verificá el texto completo para contrastar afirmaciones específicas.",
                    source_name=INFOLEG_SOURCE_NAME,
                    source_url=url,
                    confidence=0.80,
                    source_type="verificado-contra-fuente",
                )

        return ValidationResult(
            verdict="sin_dato",
            explanation=(
                f"La {ref.upper()} no está en el dataset local de InfoLEG o no se pudo contactar el servicio. "
                "Verificá directamente en servicios.infoleg.gob.ar."
            ),
            source_name=INFOLEG_SOURCE_NAME,
            source_url=INFOLEG_SEARCH_URL,
            confidence=0.0,
            source_type="verificado-contra-fuente",
        )

    def _sin_dato(self, explanation: str) -> ValidationResult:
        return ValidationResult(
            verdict="sin_dato",
            explanation=explanation,
            source_name=INFOLEG_SOURCE_NAME,
            source_url=INFOLEG_SEARCH_URL,
            confidence=0.0,
            source_type="verificado-contra-fuente",
        )
