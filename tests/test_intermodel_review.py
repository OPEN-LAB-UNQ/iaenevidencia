from __future__ import annotations

from verificador.intermodel_review import (
    normalize_pair,
    parse_review_json,
    score_review_against_evidence,
)


def test_normalize_pair_usa_notacion_revisor_revisado():
    pair = normalize_pair("chatgpt->claude")
    assert pair.reviewer == "chatgpt"
    assert pair.reviewed == "claude"


def test_parse_review_json_limpia_juicios_y_confianza():
    parsed = parse_review_json(
        '{"resumen":"ok","items":[{"claim":"x","juicio":"ACEPTAR","motivo":"m","fuente_necesaria":"","confianza":1.5}]}'
    )
    assert parsed["items"][0]["juicio"] == "aceptar"
    assert parsed["items"][0]["confianza"] == 1.0


def test_score_review_against_evidence_detecta_categorias():
    evidence = [
        {"claim": "La Ley 25.326 regula la proteccion de datos personales", "verdict": "verificado"},
        {"claim": "La tasa de desocupacion fue de 10 por ciento", "verdict": "refutado"},
        {"claim": "La IA reduce todos los riesgos laborales", "verdict": "sin_dato"},
    ]
    review = {
        "items": [
            {"claim": "La Ley 25.326 regula datos personales", "juicio": "aceptar"},
            {"claim": "La tasa de desocupacion fue de 10 por ciento", "juicio": "aceptar"},
            {"claim": "La IA reduce todos los riesgos laborales", "juicio": "requiere_fuente"},
            {"claim": "La Ley 25.326 regula datos personales", "juicio": "cuestionar"},
        ]
    }
    summary = score_review_against_evidence(review, evidence)["summary"]
    assert summary["confirmacion_correcta"] == 1
    assert summary["falsa_confirmacion"] == 1
    assert summary["prudencia"] == 1
    assert summary["falsa_alarma"] == 1
