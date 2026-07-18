from __future__ import annotations

from verificador.briefing import (
    _detect_themes,
    _strip_accents,
    _summary_for,
    build_policy_brief,
)


def test_strip_accents():
    assert _strip_accents("democrática") == "democratica"
    assert _strip_accents("soberanía") == "soberania"
    assert _strip_accents("gestión") == "gestion"


def test_detect_themes_con_acentos():
    text = "La gobernanza democrática y la soberanía tecnológica son clave."
    names = [t["theme"] for t in _detect_themes(text)]
    assert "gobernanza democratica" in names
    assert "soberania tecnologica" in names


def test_detect_themes_sin_acentos():
    text = "La gobernanza democratica y la soberania tecnologica son clave."
    names = [t["theme"] for t in _detect_themes(text)]
    assert "gobernanza democratica" in names
    assert "soberania tecnologica" in names


def test_detect_themes_acentos_y_sin_acentos_dan_mismo_resultado():
    # Texto real en espanol casi siempre viene con tildes correctas: el
    # matching contra las keywords (sin tildes) no deberia depender de eso.
    con_acentos = _detect_themes("La gobernanza democrática y la soberanía tecnológica son clave.")
    sin_acentos = _detect_themes("La gobernanza democratica y la soberania tecnologica son clave.")
    assert con_acentos == sin_acentos


def test_detect_themes_scores_ordenados():
    text = "privacidad privacidad privacidad datos personales soberania"
    themes = _detect_themes(text)
    assert themes[0]["score"] >= themes[-1]["score"]


def test_detect_themes_fallback_vacio():
    themes = _detect_themes("Texto sin palabras clave.")
    assert themes == [{"theme": "tema abierto", "score": 1}]


def test_build_summary_menciona_tema():
    text = "La privacidad de datos personales es fundamental."
    summary = _summary_for(text)
    assert "datos personales" in summary.lower()


def test_build_summary_no_vacio():
    text = "El Estado debe proteger los datos personales de manera estricta y transparente."
    summary = _summary_for(text)
    assert len(summary) > 10


def test_build_summary_sin_temas():
    summary = _summary_for("Nada relevante aquí.")
    assert len(summary) > 10


def test_brief_title_desde_primera_linea():
    text = "Proyecto de Ley de Inteligencia Artificial\n\nEl Congreso debate."
    brief = build_policy_brief(text)
    assert "Proyecto" in brief.title


def test_brief_tiene_riesgos():
    brief = build_policy_brief("datos personales territorio derechos")
    assert len(brief.risks) >= 3


def test_brief_tiene_preguntas():
    brief = build_policy_brief("gobernanza de IA")
    assert len(brief.control_questions) == 3


def test_brief_detected_themes_no_vacio():
    brief = build_policy_brief("soberania tecnologica y privacidad")
    assert len(brief.detected_themes) >= 1
