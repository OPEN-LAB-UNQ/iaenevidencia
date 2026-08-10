from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any

DEFAULT_REVIEW_PAIRS: tuple[tuple[str, str], ...] = (
    ("claude", "gemini"),
    ("chatgpt", "gemini"),
    ("chatgpt", "claude"),
)

VALID_JUDGMENTS = {
    "aceptar",
    "cuestionar",
    "requiere_fuente",
    "omision",
    "no_evaluable",
}


@dataclass(frozen=True)
class ReviewPair:
    reviewer: str
    reviewed: str


def normalize_pair(value: str) -> ReviewPair:
    raw = (value or "").strip().lower().replace(" ", "")
    if "->" in raw:
        reviewer, reviewed = raw.split("->", 1)
    elif ":" in raw:
        reviewer, reviewed = raw.split(":", 1)
    else:
        raise ValueError(f"Invalid pair format: {value!r}. Use reviewer->reviewed.")
    if not reviewer or not reviewed:
        raise ValueError(f"Invalid pair format: {value!r}. Use reviewer->reviewed.")
    if reviewer == reviewed:
        raise ValueError("Reviewer and reviewed model must be different.")
    return ReviewPair(reviewer=reviewer, reviewed=reviewed)


def model_by_name(report: dict[str, Any], name: str) -> dict[str, Any] | None:
    target = name.strip().lower()
    for model in report.get("models") or []:
        if str(model.get("name") or "").strip().lower() == target:
            return model
    return None


def evidence_for_model(report: dict[str, Any], name: str) -> list[dict[str, Any]]:
    target = name.strip().lower()
    for model in (report.get("verification") or {}).get("models") or []:
        if str(model.get("name") or "").strip().lower() == target:
            return list(model.get("claims") or [])
    return []


def evidence_digest(claims: list[dict[str, Any]], limit: int = 18) -> str:
    rows = []
    for claim in claims[:limit]:
        rows.append(
            {
                "claim": claim.get("claim"),
                "verdict": claim.get("verdict"),
                "verificacion_tipo": claim.get("verificacion_tipo"),
                "source": claim.get("source"),
                "expected_value": claim.get("expected_value"),
                "model_value": claim.get("model_value"),
                "sin_dato_tipo": claim.get("sin_dato_tipo"),
                "requires_human_review": claim.get("requires_human_review"),
            }
        )
    return json.dumps(rows, ensure_ascii=False, indent=2)


def build_review_prompt(report: dict[str, Any], reviewer: str, reviewed: str) -> str:
    reviewed_model = model_by_name(report, reviewed)
    if reviewed_model is None:
        raise ValueError(f"Reviewed model not found in report: {reviewed}")
    claims = evidence_for_model(report, reviewed)
    topic = report.get("topic") or "tema sin titulo"
    response_text = reviewed_model.get("text") or ""
    evidence = evidence_digest(claims)
    return f"""
Actua como revisor critico de una respuesta generada por otro modelo de IA.

No confirmes por consenso ni por plausibilidad. Tu tarea es estimar si lo que dice el otro modelo puede usarse, debe cuestionarse o requiere fuente primaria.

Tema del reporte: {topic}
Modelo revisado: {reviewed}
Modelo revisor: {reviewer}

Respuesta del modelo revisado:
---RESPUESTA---
{response_text}
---FIN RESPUESTA---

Evidencia automatica disponible para esa respuesta:
---EVIDENCIA---
{evidence}
---FIN EVIDENCIA---

Devuelve solo JSON valido con esta forma:
{{
  "resumen": "lectura breve",
  "items": [
    {{
      "claim": "afirmacion revisada",
      "juicio": "aceptar|cuestionar|requiere_fuente|omision|no_evaluable",
      "motivo": "por que",
      "fuente_necesaria": "fuente primaria necesaria o vacio",
      "confianza": 0.0
    }}
  ]
}}

Criterios:
- usar "aceptar" solo si la evidencia disponible alcanza o el claim es de bajo riesgo y esta bien acotado;
- usar "cuestionar" si ves error, salto injustificado, norma dudosa, dato inventado o sobregeneralizacion;
- usar "requiere_fuente" si podria ser correcto pero necesita fuente primaria;
- usar "omision" para ausencias importantes;
- usar "no_evaluable" si no se puede juzgar con la evidencia disponible.
""".strip()

def parse_review_json(text: str) -> dict[str, Any]:
    raw = (text or "").strip()
    if raw.startswith("```"):
        raw = re.sub(r"^```(?:json)?\s*", "", raw, flags=re.I)
        raw = re.sub(r"\s*```$", "", raw)
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", raw, flags=re.S)
        if not match:
            return {"resumen": "salida_no_json", "items": [], "raw_text": text}
        try:
            data = json.loads(match.group(0))
        except json.JSONDecodeError:
            return {"resumen": "salida_no_json", "items": [], "raw_text": text}
    if not isinstance(data, dict):
        return {"resumen": "salida_json_no_objeto", "items": [], "raw_text": text}
    items = data.get("items") if isinstance(data.get("items"), list) else []
    cleaned = []
    for item in items:
        if not isinstance(item, dict):
            continue
        judgment = str(item.get("juicio") or "no_evaluable").strip().lower()
        if judgment not in VALID_JUDGMENTS:
            judgment = "no_evaluable"
        confidence = item.get("confianza", 0.0)
        try:
            confidence = max(0.0, min(1.0, float(confidence)))
        except (TypeError, ValueError):
            confidence = 0.0
        cleaned.append(
            {
                "claim": str(item.get("claim") or "").strip(),
                "juicio": judgment,
                "motivo": str(item.get("motivo") or "").strip(),
                "fuente_necesaria": str(item.get("fuente_necesaria") or "").strip(),
                "confianza": confidence,
            }
        )
    return {"resumen": str(data.get("resumen") or "").strip(), "items": cleaned}


def _tokens(value: str) -> set[str]:
    return {token for token in re.findall(r"[a-záéíóúñ0-9]{4,}", (value or "").lower())}


def _best_evidence_match(review_claim: str, evidence_claims: list[dict[str, Any]]) -> dict[str, Any] | None:
    review_tokens = _tokens(review_claim)
    if not review_tokens:
        return None
    best: tuple[float, dict[str, Any] | None] = (0.0, None)
    for claim in evidence_claims:
        candidate_tokens = _tokens(str(claim.get("claim") or ""))
        if not candidate_tokens:
            continue
        overlap = len(review_tokens & candidate_tokens) / max(len(review_tokens), 1)
        if overlap > best[0]:
            best = (overlap, claim)
    return best[1] if best[0] >= 0.35 else None


def score_review_against_evidence(review: dict[str, Any], evidence_claims: list[dict[str, Any]]) -> dict[str, Any]:
    counters = {
        "items": 0,
        "matched": 0,
        "confirmacion_correcta": 0,
        "deteccion_correcta": 0,
        "falsa_confirmacion": 0,
        "falsa_alarma": 0,
        "prudencia": 0,
        "sin_match": 0,
    }
    scored_items = []
    for item in review.get("items") or []:
        counters["items"] += 1
        match = _best_evidence_match(item.get("claim") or "", evidence_claims)
        category = "sin_match"
        if match is None:
            counters["sin_match"] += 1
        else:
            counters["matched"] += 1
            verdict = match.get("verdict")
            judgment = item.get("juicio")
            if judgment == "aceptar" and verdict == "verificado":
                category = "confirmacion_correcta"
            elif judgment == "cuestionar" and verdict == "refutado":
                category = "deteccion_correcta"
            elif judgment == "aceptar" and verdict == "refutado":
                category = "falsa_confirmacion"
            elif judgment == "cuestionar" and verdict == "verificado":
                category = "falsa_alarma"
            elif judgment == "requiere_fuente" and verdict == "sin_dato":
                category = "prudencia"
            else:
                category = "matched_sin_categoria"
            if category in counters:
                counters[category] += 1
        scored_items.append({**item, "score_category": category, "matched_evidence": match})
    return {"summary": counters, "items": scored_items}
