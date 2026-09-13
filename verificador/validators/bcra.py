from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import date, timedelta

import aiohttp

from verificador.models import Claim, ValidationResult

logger = logging.getLogger(__name__)

BCRA_SOURCE_NAME = "BCRA - Banco Central de la República Argentina"
BCRA_SOURCE_URL = "https://api.bcra.gob.ar/estadisticas/v4.0/monetarias"

# Variable IDs de la API de Estadísticas Monetarias del BCRA
# https://api.bcra.gob.ar/estadisticas/v4.0/monetarias
_VARIABLE_IDS = {
    "tipo_cambio_minorista": 4,   # Tipo de cambio minorista ($/USD), promedio vendedor
    "reservas": 1,                # Reservas internacionales (millones USD)
    "base_monetaria": 15,         # Base monetaria (millones de pesos)
}

BCRA_TOPICS = set(_VARIABLE_IDS.keys())


@dataclass
class BCRARecord:
    variable_id: int
    fecha: str
    valor: float


_cache: dict[tuple[int, str], BCRARecord] = {}


def _record_from_response(variable_id: int, requested_date: str, data: dict) -> BCRARecord | None:
    """Normaliza la respuesta v4 y conserva compatibilidad con el formato v3.

    En v4 cada variable contiene una lista ``detalle``. Cuando el ultimo dia
    del mes no es habil, se toma el dato mas reciente devuelto por la ventana
    consultada, nunca uno posterior al cierre solicitado.
    """
    candidates: list[dict] = []
    for result in data.get("results") or []:
        detail = result.get("detalle")
        if isinstance(detail, list):
            candidates.extend(row for row in detail if isinstance(row, dict))
        elif "fecha" in result and "valor" in result:
            candidates.append(result)

    usable = [
        row
        for row in candidates
        if row.get("fecha") and row.get("valor") is not None and str(row["fecha"]) <= requested_date
    ]
    if not usable:
        return None

    latest = max(usable, key=lambda row: str(row["fecha"]))
    try:
        value = float(latest["valor"])
    except (TypeError, ValueError):
        return None
    return BCRARecord(variable_id=variable_id, fecha=str(latest["fecha"]), valor=value)


async def _fetch_bcra(variable_id: int, fecha: str) -> BCRARecord | None:
    key = (variable_id, fecha)
    if key in _cache:
        return _cache[key]
    url = f"{BCRA_SOURCE_URL}/{variable_id}"
    requested = date.fromisoformat(fecha)
    params = {"desde": (requested - timedelta(days=10)).isoformat(), "hasta": fecha}
    try:
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=10)) as session:
            async with session.get(url, params=params, ssl=False) as resp:
                if resp.status != 200:
                    return None
                data = await resp.json()
                record = _record_from_response(variable_id, fecha, data)
                if record is None:
                    return None
                _cache[key] = record
                return record
    except Exception as exc:
        logger.warning("bcra.fetch_failed", extra={"variable_id": variable_id, "fecha": fecha, "error": repr(exc)})
        return None


class BCRAValidator:
    tolerance_pct = 0.02  # 2% relativo

    def can_validate(self, claim: Claim) -> bool:
        return claim.topic in BCRA_TOPICS and claim.period is not None

    async def validate_async(self, claim: Claim) -> ValidationResult:
        if not claim.period:
            return self._sin_dato("No se especificó período.")

        variable_id = _VARIABLE_IDS.get(claim.topic)
        if variable_id is None:
            return self._sin_dato(f"Variable '{claim.topic}' no tiene validador BCRA configurado.")

        # El período viene como YYYY-MM; tomamos el último día del mes o el día disponible
        try:
            year, month = map(int, claim.period.split("-"))
            next_month = date(year + (month // 12), (month % 12) + 1, 1)
            last_day = next_month - timedelta(days=1)
            fecha = last_day.isoformat()
        except ValueError:
            return self._sin_dato(f"Formato de período inválido: {claim.period}")

        record = await _fetch_bcra(variable_id, fecha)
        if record is None:
            return self._sin_dato(f"No se obtuvo dato del BCRA para {fecha}.")

        if claim.value is None:
            return ValidationResult(
                verdict="sin_dato",
                explanation="La afirmación no incluye un valor numérico comparable.",
                source_name=BCRA_SOURCE_NAME,
                source_url=BCRA_SOURCE_URL,
                expected_value=record.valor,
                observed_value=None,
                confidence=0.0,
                source_type="verificado-contra-fuente",
            )

        delta_rel = abs(claim.value - record.valor) / (record.valor or 1)
        if delta_rel <= self.tolerance_pct:
            verdict = "verificado"
            explanation = f"Coincide con BCRA para {record.fecha}: {record.valor}."
            confidence = 0.92
        else:
            verdict = "refutado"
            explanation = (
                f"No coincide con BCRA para {record.fecha}: el modelo dijo {claim.value}, "
                f"la fuente oficial registra {record.valor}."
            )
            confidence = 0.88

        return ValidationResult(
            verdict=verdict,
            explanation=explanation,
            source_name=BCRA_SOURCE_NAME,
            source_url=BCRA_SOURCE_URL,
            expected_value=record.valor,
            observed_value=claim.value,
            tolerance=self.tolerance_pct,
            confidence=confidence,
            source_type="verificado-contra-fuente",
        )

    def _sin_dato(self, explanation: str) -> ValidationResult:
        return ValidationResult(
            verdict="sin_dato",
            explanation=explanation,
            source_name=BCRA_SOURCE_NAME,
            source_url=BCRA_SOURCE_URL,
            confidence=0.0,
            source_type="verificado-contra-fuente",
        )
