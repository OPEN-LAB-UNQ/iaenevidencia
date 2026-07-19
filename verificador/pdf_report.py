from __future__ import annotations

import re
from datetime import datetime
from io import BytesIO
from textwrap import shorten

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (
    KeepTogether,
    ListFlowable,
    ListItem,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from .briefing import normalize_text


BRAND = colors.HexColor("#0b1f33")
GREEN = colors.HexColor("#2f80b9")
BLUE = colors.HexColor("#75aadb")
GOLD = colors.HexColor("#f6b40e")
TEXT = colors.HexColor("#354b63")
MUTED = colors.HexColor("#65758a")
LINE = colors.HexColor("#d7e4ef")
SOFT = colors.HexColor("#eef6fc")


def build_executive_pdf(report: dict) -> bytes:
    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=18 * mm,
        rightMargin=18 * mm,
        topMargin=15 * mm,
        bottomMargin=15 * mm,
        title="Reporte ejecutivo IA en Evidencia",
        author="IA en Evidencia",
    )
    styles = _styles()
    story = []

    topic = report.get("topic") or "Tema analizado"
    created_at = report.get("created_at") or datetime.now().strftime("%Y-%m-%d %H:%M")
    brief = report.get("brief") or {}
    report_type = report.get("report_type") or {}
    verification = report.get("verification") or {}
    template = _report_template(report)
    ethical_lens = report.get("ethical_lens") or {}

    total = int(verification.get("total_claims") or report_type.get("total_claims") or 0)
    verified = int(verification.get("verified_claims") or report_type.get("verified_claims") or 0)
    refuted = int(verification.get("refuted_claims") or 0)

    story.append(Paragraph("IA EN EVIDENCIA", styles["Eyebrow"]))
    story.append(Spacer(1, 5))
    story.append(Paragraph("Reporte ejecutivo", styles["Title"]))
    story.append(Paragraph(_xml(topic), styles["Subtitle"]))
    story.append(Spacer(1, 10))
    story.append(_table(
        [
            ["Fecha", created_at],
            ["Estado", report_type.get("label") or "Lectura orientativa"],
            ["Tipo de caso", template.get("title") or "Comparacion de modelos"],
            ["Claims", f"{total} detectados / {verified} verificados / {refuted} refutados"],
            ["Uso recomendado", report_type.get("recommended_use") or "Revisar antes de compartir"],
            ["Enfoque etico", ethical_lens.get("label") or "Sin enfoque especifico"],
        ],
        col_widths=[42 * mm, 112 * mm],
    ))
    story.append(Spacer(1, 9))

    story.append(_section_label("HALLAZGO PRINCIPAL", styles))
    story.append(Paragraph(_xml(report_type.get("executive_summary") or "Sin conclusion ejecutiva disponible."), styles["Body"]))
    story.append(Spacer(1, 7))

    story.append(_section_label("LECTURA PARA DECIDIR", styles))
    story.append(_decision_table(report))
    story.append(Spacer(1, 7))

    story.append(_section_label("CONDICIONES DE PRUEBA", styles))
    story.append(_proof_conditions_table(report))
    story.append(Spacer(1, 7))

    story.append(_section_label("COMO LEER ESTE CASO", styles))
    story.append(Paragraph(_xml(template.get("focus") or "Separar respuestas de modelos, claims verificables y preguntas pendientes."), styles["Body"]))
    story.append(_bullet_list(_top(template.get("sections") or [], 4), styles))
    story.append(Spacer(1, 7))

    story.append(_two_column_lists(
        styles,
        "3 riesgos a mirar",
        _top(brief.get("risks") or [], 3),
        "3 preguntas de control",
        _top(brief.get("control_questions") or [], 3),
    ))
    story.append(Spacer(1, 8))

    story.append(_section_label("FUENTES Y LIMITES", styles))
    source_note = (
        "El informe distingue evidencia verificada de lectura orientativa. "
        "Si un claim no queda cubierto por fuente primaria, debe presentarse como punto a verificar."
    )
    story.append(Paragraph(_xml(source_note), styles["Body"]))
    context_refs = report.get("context_references") or []
    if context_refs:
        rows = [["Referencia", "No omitir"]]
        for item in context_refs[:3]:
            rows.append([item.get("title", "-"), "; ".join((item.get("facts") or [])[:2])])
        story.append(_table(rows, col_widths=[44 * mm, 110 * mm]))
    else:
        story.append(Paragraph(_xml("No se activaron referencias argentinas especificas para este tema."), styles["Small"]))

    story.append(Spacer(1, 8))
    story.append(_section_label("RESPUESTA PUBLICA SUGERIDA", styles))
    story.append(Paragraph(_xml(shorten(_plain(brief.get("public_response") or "Sin respuesta sugerida."), width=900, placeholder=" [...]")), styles["Body"]))

    doc.build(story, onFirstPage=_footer, onLaterPages=_footer)
    return buffer.getvalue()


def build_analysis_pdf(report: dict) -> bytes:
    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=18 * mm,
        rightMargin=18 * mm,
        topMargin=16 * mm,
        bottomMargin=16 * mm,
        title="Reporte IA en Evidencia",
        author="IA en Evidencia",
    )
    styles = _styles()
    story = []

    topic = report.get("topic") or "Tema analizado"
    created_at = report.get("created_at") or datetime.now().strftime("%Y-%m-%d %H:%M")
    brief = report.get("brief") or {}
    models = report.get("models") or []
    report_type = report.get("report_type") or {}
    verification = report.get("verification") or {}
    ethical_lens = report.get("ethical_lens") or {}
    template = _report_template(report)

    story.extend(_cover(styles, topic, created_at, report_type, ethical_lens))
    story.append(Spacer(1, 10))
    story.append(_section_label("SEMAFORO DE CONFIABILIDAD", styles))
    story.append(_confidence_table(report, styles))
    story.append(Spacer(1, 10))
    story.append(_section_label("CONCLUSION EJECUTIVA", styles))
    story.append(Paragraph(_xml(report_type.get("executive_summary") or "Sin conclusion ejecutiva disponible."), styles["Body"]))
    story.append(Spacer(1, 6))
    story.append(_table(
        [
            ["Tipo de salida", report_type.get("label") or "Sin clasificar"],
            ["Tipo de caso", template.get("title") or "Comparacion de modelos"],
            ["Enfoque etico", ethical_lens.get("label") or "Sin enfoque especifico"],
            ["Uso recomendado", report_type.get("recommended_use") or "Revisar metodologicamente antes de compartir"],
            ["Claims detectados", str(verification.get("total_claims", report_type.get("total_claims", 0)))],
            ["Claims verificados", str(verification.get("verified_claims", report_type.get("verified_claims", 0)))],
        ],
        col_widths=[42 * mm, 112 * mm],
    ))
    story.append(Spacer(1, 10))

    story.append(_section_label("LECTURA PARA DECIDIR", styles))
    story.append(_decision_table(report))
    story.append(Spacer(1, 10))

    story.append(_section_label("PLANTILLA DE LECTURA DEL CASO", styles))
    story.append(Paragraph(_xml(template.get("focus") or "Separar respuestas de modelos, claims verificables y preguntas pendientes."), styles["Body"]))
    story.append(_bullet_list(_top(template.get("sections") or [], 4), styles))
    story.append(Spacer(1, 10))

    story.append(_section_label("CONDICIONES DE PRUEBA", styles))
    story.append(_proof_conditions_table(report))
    story.append(Spacer(1, 10))

    story.append(_section_label("QUE APRENDIMOS DE ESTE ANALISIS", styles))
    story.append(_learning_table(report, styles))
    story.append(Spacer(1, 10))

    if ethical_lens:
        story.append(_section_label("PERSPECTIVA ETICA DECLARADA", styles))
        story.append(Paragraph(
            _xml(
                f"{ethical_lens.get('label', 'Enfoque etico')}: "
                f"{ethical_lens.get('short', 'El analisis fue generado desde un marco etico explicito.')}"
            ),
            styles["Body"],
        ))
        story.append(Spacer(1, 8))

    story.append(_section_label("LECTURA DE IA EN EVIDENCIA", styles))
    story.append(Paragraph(_xml(brief.get("summary") or "Sin sintesis disponible."), styles["Body"]))
    story.append(Spacer(1, 8))

    story.append(_two_column_lists(
        styles,
        "Riesgos a mirar",
        brief.get("risks") or [],
        "Preguntas de control",
        brief.get("control_questions") or [],
    ))
    story.append(Spacer(1, 10))

    themes = brief.get("detected_themes") or []
    if themes:
        rows = [["Tema detectado", "Puntaje"]]
        rows += [[item.get("theme", "-"), str(item.get("score", "-"))] for item in themes]
        story.append(_section_label("TEMAS DETECTADOS", styles))
        story.append(_table(rows, col_widths=[120 * mm, 34 * mm]))
        story.append(Spacer(1, 8))

    story.append(_section_label("FUENTES Y VERIFICACION", styles))
    story.append(Paragraph(
        _xml(
            "El reporte separa lectura orientativa de verificacion contra fuente. "
            "En esta version hay fuentes oficiales e institucionales integradas por dominio: INDEC y BCRA para datos economicos, "
            "InfoLEG y Boletin Oficial para normativa y actos administrativos, AAIP, Ley 25.326, Ley 27.699 y Convenio 108+ "
            "para datos personales, fuentes laborales como INDEC/EPH, Ley 20.744, InfoLEG, Boletin Oficial, OIT, organismos laborales, "
            "convenios colectivos y participacion sindical, "
            "y marcos como SIGEN, UNESCO, OCDE, AI Act y Cancilleria cuando el tema lo requiere. "
            "Cuando falta un dato local exacto, el claim queda trazado como sin_dato en vez de presentarse como verdad."
        ),
        styles["Body"],
    ))
    context_refs = report.get("context_references") or []
    context_omissions = report.get("context_omissions") or []
    if context_refs or context_omissions:
        story.append(Spacer(1, 8))
        story.append(_section_label("CONTEXTO ARGENTINO OBLIGATORIO", styles))
        if context_refs:
            rows = [["Referencia", "Puntos que no deberian omitirse"]]
            for item in context_refs:
                rows.append([
                    item.get("title", "-"),
                    "; ".join(item.get("facts") or []),
                ])
            story.append(_table(rows, col_widths=[44 * mm, 110 * mm]))
        if context_omissions:
            story.append(Spacer(1, 6))
            rows = [["Modelo", "Omission detectada"]]
            for item in context_omissions:
                rows.append([item.get("model", "-"), item.get("message", "-")])
            story.append(_table(rows, col_widths=[38 * mm, 116 * mm]))

    story.append(PageBreak())
    story.append(_section_label("RESPUESTAS DE LOS MODELOS", styles))
    for model in models:
        story.append(_model_block(model, styles))
        story.append(Spacer(1, 8))

    story.append(PageBreak())
    story.append(_section_label("RESPUESTA PUBLICA SUGERIDA", styles))
    story.append(Paragraph(_xml(brief.get("public_response") or "Sin respuesta sugerida."), styles["Body"]))

    doc.build(story, onFirstPage=_footer, onLaterPages=_footer)
    return buffer.getvalue()


def _cover(styles, topic: str, created_at: str, report_type: dict, ethical_lens: dict | None = None):
    ethical_lens = ethical_lens or {}
    return [
        Paragraph("IA EN EVIDENCIA", styles["Eyebrow"]),
        Spacer(1, 6),
        Paragraph("Reporte de analisis", styles["Title"]),
        Spacer(1, 8),
        Paragraph(_xml(topic), styles["Subtitle"]),
        Spacer(1, 14),
        _table(
            [
                ["Fecha", created_at],
                ["Tipo", report_type.get("label") or "Sin clasificar"],
                ["Enfoque etico", ethical_lens.get("label") or "Sin enfoque especifico"],
                ["Alcance", "Comparacion de modelos, lectura de riesgos y fuentes de contraste"],
                ["Uso", "Documento descargable para compartir o enviar"],
            ],
            col_widths=[34 * mm, 120 * mm],
        ),
    ]


def _styles():
    base = getSampleStyleSheet()
    return {
        "Title": ParagraphStyle(
            "Title",
            parent=base["Title"],
            fontName="Helvetica-Bold",
            fontSize=28,
            leading=32,
            textColor=BRAND,
            alignment=TA_LEFT,
            spaceAfter=8,
        ),
        "Subtitle": ParagraphStyle(
            "Subtitle",
            parent=base["BodyText"],
            fontName="Helvetica",
            fontSize=14,
            leading=20,
            textColor=TEXT,
        ),
        "Eyebrow": ParagraphStyle(
            "Eyebrow",
            parent=base["BodyText"],
            fontName="Helvetica-Bold",
            fontSize=9,
            leading=12,
            textColor=GREEN,
            uppercase=True,
            spaceAfter=2,
        ),
        "Section": ParagraphStyle(
            "Section",
            parent=base["Heading2"],
            fontName="Helvetica-Bold",
            fontSize=12,
            leading=15,
            textColor=GREEN,
            spaceBefore=8,
            spaceAfter=6,
        ),
        "H3": ParagraphStyle(
            "H3",
            parent=base["Heading3"],
            fontName="Helvetica-Bold",
            fontSize=11,
            leading=14,
            textColor=BRAND,
            spaceAfter=4,
        ),
        "Body": ParagraphStyle(
            "Body",
            parent=base["BodyText"],
            fontName="Helvetica",
            fontSize=9.5,
            leading=14,
            textColor=TEXT,
            spaceAfter=5,
        ),
        "Small": ParagraphStyle(
            "Small",
            parent=base["BodyText"],
            fontName="Helvetica",
            fontSize=8,
            leading=11,
            textColor=MUTED,
        ),
    }


def _section_label(text: str, styles):
    return Paragraph(_xml(text), styles["Section"])


def _two_column_lists(styles, left_title: str, left_items: list[str], right_title: str, right_items: list[str]):
    left = [_section_label(left_title.upper(), styles), _bullet_list(left_items, styles)]
    right = [_section_label(right_title.upper(), styles), _bullet_list(right_items, styles)]
    table = Table([[left, right]], colWidths=[76 * mm, 76 * mm], hAlign="LEFT")
    table.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("BACKGROUND", (0, 0), (-1, -1), colors.white),
        ("BOX", (0, 0), (-1, -1), 0.5, LINE),
        ("INNERGRID", (0, 0), (-1, -1), 0.5, LINE),
        ("LEFTPADDING", (0, 0), (-1, -1), 10),
        ("RIGHTPADDING", (0, 0), (-1, -1), 10),
        ("TOPPADDING", (0, 0), (-1, -1), 8),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
    ]))
    return table


def _bullet_list(items: list[str], styles):
    if not items:
        items = ["Sin elementos detectados."]
    return ListFlowable(
        [ListItem(Paragraph(_xml(item), styles["Body"]), leftIndent=8) for item in items],
        bulletType="bullet",
        leftIndent=10,
        bulletFontName="Helvetica",
        bulletFontSize=7,
    )


def _confidence_table(report: dict, styles):
    report_type = report.get("report_type") or {}
    verification = report.get("verification") or {}
    total = int(verification.get("total_claims") or report_type.get("total_claims") or 0)
    verified = int(verification.get("verified_claims") or report_type.get("verified_claims") or 0)
    refuted = int(verification.get("refuted_claims") or 0)
    label = "Alerta: claim refutado" if refuted else report_type.get("label") or "Lectura orientativa"
    rows = [
        ["Estado", label],
        ["Claims detectados", str(total)],
        ["Claims contrastados", str(verified)],
        ["Claims refutados", str(refuted)],
    ]
    return _table(rows, col_widths=[42 * mm, 112 * mm])


def _proof_conditions_table(report: dict):
    verification = report.get("verification") or {}
    report_type = report.get("report_type") or {}
    models = report.get("models") or []
    refs = report.get("context_references") or []
    omissions = report.get("context_omissions") or []
    total = int(verification.get("total_claims") or report_type.get("total_claims") or 0)
    verified = int(verification.get("verified_claims") or report_type.get("verified_claims") or 0)
    refuted = int(verification.get("refuted_claims") or 0)
    unknown = int(verification.get("unknown_claims") or max(total - verified - refuted, 0))
    model_labels = [model.get("label") or model.get("name") or "Modelo" for model in models]
    ok_models = [model for model in models if model.get("text") and not model.get("error")]
    source_names = [item.get("source_name") or item.get("title") for item in refs if item.get("source_name") or item.get("title")]
    if not source_names:
        source_names = [_source_scope_text(report)]
    orientative = "Si" if total == 0 or unknown > 0 or report_type.get("kind") in {"impacto", "orientativo"} else "No"
    rows = [
        ["Consigna exacta", report.get("topic") or "Sin consigna guardada"],
        ["Fecha y hora", report.get("created_at") or "Sin fecha guardada"],
        ["Modelos consultados", ", ".join(model_labels) if model_labels else "Sin modelos guardados"],
        ["Respuestas utiles", f"{len(ok_models)} de {len(models)} con respuesta util"],
        ["Fuentes de contraste", "; ".join(source_names)],
        ["Que se pudo verificar", f"{verified} claim(s) contrastado(s)"],
        ["Que fue refutado", f"{refuted} claim(s) refutado(s)"],
        ["Que quedo sin dato", f"{unknown} claim(s) sin dato automatico"],
        ["Lectura orientativa", orientative],
        ["Omisiones locales", f"{len(omissions)} omision(es) de contexto local detectada(s)"],
    ]
    return _table(rows, col_widths=[46 * mm, 108 * mm])


def _source_scope_text(report: dict) -> str:
    refs = report.get("context_references") or []
    names = [item.get("source_name") or item.get("title") for item in refs if item.get("source_name") or item.get("title")]
    if names:
        return "; ".join(dict.fromkeys(names))
    return (
        "Fuentes integradas segun dominio: INDEC, BCRA, InfoLEG, Boletin Oficial, AAIP, Ley 25.326, "
        "Ley 27.699, Convenio 108+, SIGEN, UNESCO/OCDE/AI Act, Cancilleria y referencias laborales "
        "como INDEC/EPH, Ley 20.744, InfoLEG, Boletin Oficial, OIT, organismos laborales, convenios "
        "colectivos y participacion sindical cuando aplican."
    )


def _decision_table(report: dict):
    verification = report.get("verification") or {}
    report_type = report.get("report_type") or {}
    total = int(verification.get("total_claims") or report_type.get("total_claims") or 0)
    verified = int(verification.get("verified_claims") or report_type.get("verified_claims") or 0)
    refuted = int(verification.get("refuted_claims") or 0)
    unknown = int(verification.get("unknown_claims") or max(total - verified - refuted, 0))
    omissions = report.get("context_omissions") or []

    if refuted:
        can_say = f"Se detectaron {refuted} claim(s) refutado(s). Sirve para mostrar riesgo o error, no para validar el modelo."
        dont_say = "No presentar la respuesta como confiable hasta revisar el claim refutado y su fuente primaria."
    elif verified and unknown == 0:
        can_say = f"Hay {verified} claim(s) contrastado(s) y no quedaron claims sin dato automatico en la capa disponible."
        dont_say = "No implica que todo el tema este resuelto; solo cubre los claims detectados y las fuentes cargadas."
    elif verified:
        can_say = f"Hay una parte verificable: {verified} claim(s) contrastado(s) contra fuente."
        dont_say = f"No afirmar que el informe esta totalmente verificado: quedaron {unknown} claim(s) sin dato automatico."
    else:
        can_say = "Sirve como comparacion de modelos y matriz de preguntas para decidir que evidencia pedir."
        dont_say = "No presentarlo como verificacion factual: no hubo claims contrastados por la capa automatica."

    if omissions:
        dont_say += " Tambien hay omisiones de contexto argentino que deben revisarse."

    rows = [
        ["Que se puede afirmar", can_say],
        ["Que no conviene afirmar", dont_say],
        ["Proximo paso", (report_type.get("recommended_use") or "Revisar evidencia antes de compartir.")],
        ["Alcance de fuentes", _source_scope_text(report)],
    ]
    return _table(rows, col_widths=[46 * mm, 108 * mm])


def _learning_table(report: dict, styles):
    rows = [["Lectura", "Hallazgo"]]
    rows.extend(_report_learnings(report))
    return _table(rows, col_widths=[48 * mm, 106 * mm])


def _report_learnings(report: dict) -> list[list[str]]:
    models = report.get("models") or []
    verification = report.get("verification") or {}
    by_name_claims = {
        item.get("label") or str(item.get("name") or "Modelo").title(): len(item.get("claims") or [])
        for item in verification.get("models") or []
    }
    ok_models = [model for model in models if model.get("text") and not model.get("error")]
    if ok_models:
        most_specific = max(ok_models, key=lambda model: (by_name_claims.get(model.get("label"), 0), len(model.get("text") or "")))
        specific_text = f"{most_specific.get('label')} fue la respuesta mas especifica por claims detectados y/o extension util."
    else:
        specific_text = "Ningun modelo devolvio texto suficiente para comparar especificidad."

    caution_terms = ("no puedo", "no tengo", "no cuento", "sin fuente", "no es posible", "no estoy seguro", "habria que")
    cautious = max(
        ok_models,
        key=lambda model: sum((model.get("text") or "").lower().count(term) for term in caution_terms),
    ) if ok_models else None
    cautious_text = f"{cautious.get('label')} marco mas limites o necesidad de fuente." if cautious else "No se detectaron marcas claras de cautela."

    omissions = report.get("context_omissions") or []
    if omissions:
        omitted_models = sorted({item.get("model") for item in omissions if item.get("model")})
        omission_text = "Omisiones de contexto argentino en: " + ", ".join(omitted_models) + "."
    else:
        omission_text = "No se registraron omisiones automaticas de contexto argentino obligatorio."

    total = int(verification.get("total_claims") or 0)
    verified = int(verification.get("verified_claims") or 0)
    unknown = int(verification.get("unknown_claims") or max(total - verified, 0))
    if total == 0:
        source_text = "No hubo claims verificables automaticamente; leer como orientativo o matriz de preguntas."
    elif unknown:
        source_text = f"Quedaron {unknown} claim(s) sin fuente automatica; pedir fuente primaria o ampliar validadores."
    else:
        source_text = "Los claims detectados quedaron cubiertos por la capa de contraste disponible."

    return [
        ["Modelo mas especifico", specific_text],
        ["Modelo mas cauteloso", cautious_text],
        ["Omisiones detectadas", omission_text],
        ["Fuente que falta", source_text],
    ]


def _model_block(model: dict, styles):
    name = normalize_text(model.get("label") or model.get("name") or "Modelo")
    meta = " - ".join(normalize_text(str(part)) for part in [model.get("model"), model.get("latency")] if part)
    status = "Error" if model.get("error") else "Respondio"
    text = normalize_text(model.get("text") or model.get("error") or "Sin respuesta.")
    text = _plain(text)
    title = Paragraph(_xml(name), styles["H3"])
    meta_p = Paragraph(_xml(f"{status} - {meta}" if meta else status), styles["Small"])
    body = Paragraph(_xml(shorten(text, width=2200, placeholder=" [...]")), styles["Body"])
    block = Table([[title, meta_p], [body, ""]], colWidths=[105 * mm, 48 * mm])
    block.setStyle(TableStyle([
        ("SPAN", (0, 1), (1, 1)),
        ("BOX", (0, 0), (-1, -1), 0.5, LINE),
        ("BACKGROUND", (0, 0), (-1, 0), SOFT),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 9),
        ("RIGHTPADDING", (0, 0), (-1, -1), 9),
        ("TOPPADDING", (0, 0), (-1, -1), 7),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
    ]))
    return KeepTogether(block)


def _table(rows, col_widths=None):
    table = Table([[ _xml(str(cell)) for cell in row] for row in rows], colWidths=col_widths, hAlign="LEFT")
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), BRAND),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTNAME", (0, 1), (-1, -1), "Helvetica"),
        ("FONTSIZE", (0, 0), (-1, -1), 8.5),
        ("LEADING", (0, 0), (-1, -1), 11),
        ("GRID", (0, 0), (-1, -1), 0.5, LINE),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 7),
        ("RIGHTPADDING", (0, 0), (-1, -1), 7),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
    ]))
    return table


def _footer(canvas, doc):
    canvas.saveState()
    canvas.setStrokeColor(LINE)
    canvas.line(doc.leftMargin, 12 * mm, A4[0] - doc.rightMargin, 12 * mm)
    canvas.setStrokeColor(GOLD)
    canvas.line(doc.leftMargin, 13.5 * mm, doc.leftMargin + 28 * mm, 13.5 * mm)
    canvas.setFillColor(MUTED)
    canvas.setFont("Helvetica", 8)
    canvas.drawString(doc.leftMargin, 8 * mm, "IA en Evidencia")
    canvas.drawRightString(A4[0] - doc.rightMargin, 8 * mm, f"Pagina {doc.page}")
    canvas.restoreState()


def _plain(text: str) -> str:
    text = normalize_text(text or "")
    text = re.sub(r"```.*?```", "", text, flags=re.S)
    text = re.sub(r"[*_#>`]+", "", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _top(items: list[str], limit: int) -> list[str]:
    cleaned = [normalize_text(str(item)).strip() for item in items or [] if str(item).strip()]
    return cleaned[:limit] or ["Sin elementos detectados."]


def _report_template(report: dict) -> dict:
    report_type = report.get("report_type") or {}
    template = report_type.get("template")
    if isinstance(template, dict) and template.get("title"):
        return template
    topic = normalize_text(report.get("topic") or "").lower()
    if any(term in topic for term in ("inflacion", "ipc", "indec", "canasta")):
        return {
            "title": "Datos economicos verificables",
            "focus": "Dato, periodo, fuente estadistica y comparabilidad.",
            "sections": [
                "Identificar periodo exacto del dato.",
                "Separar variacion mensual, interanual y acumulada.",
                "Contrastar contra INDEC u organismo oficial correspondiente.",
                "Marcar si el modelo mezcla fechas, indices o metodologias.",
            ],
        }
    if any(term in topic for term in ("ley", "infoleg", "esi", "ive", "dnu", "decreto", "boletin", "25326", "27699", "sociedades")):
        return {
            "title": "Normativa argentina",
            "focus": "Norma citada, vigencia, alcance juridico y omisiones relevantes.",
            "sections": [
                "Verificar nombre y numero de norma.",
                "Revisar vigencia, fecha y fuente primaria.",
                "Distinguir texto legal de interpretacion politica o doctrinaria.",
                "Detectar articulos, convenios, modificatorias o proyectos argentinos omitidos.",
            ],
        }
    if any(term in topic for term in ("datos personales", "aaip", "convenio 108", "108+", "privacidad")):
        return {
            "title": "Datos personales y automatizacion",
            "focus": "Base legal, finalidad, minimizacion, derechos y control de decisiones automatizadas.",
            "sections": [
                "Revisar Ley 25.326, AAIP y normativa complementaria.",
                "Incluir Ley 27.699 y Convenio 108+ cuando corresponda.",
                "Preguntar si hay datos sensibles, individuales, agregados o sinteticos.",
                "Exigir acceso, rectificacion, explicacion e impugnacion.",
            ],
        }
    if any(term in topic for term in ("gemelo digital", "subsid", "jubil", "algoritmo", "politica publica", "sistema predictivo")):
        return {
            "title": "Impacto social, laboral y territorial",
            "focus": "Riesgos, actores afectados, datos usados, proveedor y control democratico.",
            "sections": [
                "Identificar a quien afecta el sistema y en que territorio.",
                "Pedir datos usados, finalidad, proveedor y responsable politico.",
                "Revisar sesgos, errores, explicabilidad y canal de reclamo.",
                "Separar promesa tecnologica de evidencia disponible.",
            ],
        }
    return {
        "title": "Comparacion de modelos",
        "focus": "Diferencias de enfoque, cautela, omisiones y claims verificables.",
        "sections": [
            "Comparar que afirma cada modelo.",
            "Detectar coincidencias y contradicciones.",
            "Separar afirmaciones verificables de lectura orientativa.",
            "Pedir fuente primaria cuando falte evidencia.",
        ],
    }


def _xml(text: str) -> str:
    return (
        str(text)
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace("\x00", "")
    )
