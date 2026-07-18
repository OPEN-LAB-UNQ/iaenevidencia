from __future__ import annotations

import json
import re
import unicodedata
from collections import Counter
from dataclasses import dataclass
from pathlib import Path


THEMES = {
    "inflacion indec": ["inflacion", "ipc", "indec", "precios", "variacion mensual", "interanual"],
    "educacion sexual integral": ["esi", "educacion sexual integral", "ley 26.150", "26150"],
    "interrupcion voluntaria del embarazo": ["ive", "interrupcion voluntaria", "ley 27.610", "27610"],
    "dnu y boletin oficial": ["dnu", "decreto", "boletin oficial", "70/2023"],
    "gobernanza democratica": ["gobernanza", "congreso", "regulacion", "democratica", "participacion"],
    "datos personales": ["datos personales", "informacion sensible", "privacidad", "proteccion de datos"],
    "soberania tecnologica": ["soberania", "corporaciones", "dependencia", "poder global"],
    "desarrollo humano": ["desarrollo humano", "dignidad", "bien comun", "justicia social", "derechos"],
    "gestion publica": ["gestion publica", "politicas publicas", "estado", "programas", "recursos"],
    "territorio": ["territorio", "territorial", "calle", "comunidad", "parajes", "asentamientos"],
    "sesgos y errores": ["sesgo", "sesgos", "errores", "algoritmos", "modelos"],
    "normativa de datos": ["ley 25.326", "25.326", "25365", "ley 27.699", "27.699", "convenio 108", "datos personales"],
    "marco regulatorio de ia": ["marco regulatorio de ia", "regulacion de ia", "normativa de inteligencia artificial"],
    "marco internacional de ia": ["marco regulatorio internacional", "normativa internacional", "reglamento europeo", "ai act", "unesco", "ocde", "oecd"],
    "convenio 108 internacional": ["consejo de europa", "coe.int", "estados partes", "ratificaron", "treatynum=223"],
    "sociedades no humanas": ["sociedades no humanas", "empresas no humanas", "agente de inteligencia artificial"],
    "semiconductores y soberania de datos": ["pax silica", "pax silicia", "silicio", "microchip", "semiconductores", "soberania de datos", "minerales criticos"],
    "relaciones laborales y mercado de trabajo": [
        "relaciones laborales",
        "mercado de trabajo",
        "trabajo en negro",
        "trabajo informal",
        "informalidad laboral",
        "empleo no registrado",
        "empleo registrado",
        "ley de contrato de trabajo",
        "ley 20.744",
        "20744",
        "rappi",
        "uber",
        "plataformas digitales",
        "trabajadores de plataformas",
        "monotributo",
        "reforma laboral",
        "indemnizacion",
        "convenio colectivo",
    ],
    "ia y gestion de personas en el trabajo": [
        "gestion de personas",
        "gestión de personas",
        "gestion de las personas",
        "gestión de las personas",
        "recursos humanos",
        "rrhh",
        "universidad nacional de quilmes",
        "unq",
        "jornadas sobre inteligencia artificial",
        "gestion de las personas en el trabajo",
        "gestión de las personas en el trabajo",
        "seleccion de personal",
        "reclutamiento",
        "entrevistas automatizadas",
        "scoring de candidatos",
        "evaluacion de desempeño",
        "evaluacion de desempeno",
        "desempeño laboral",
        "desempeno laboral",
        "productividad",
        "ausentismo",
        "capacitacion laboral",
        "desvinculaciones",
        "despidos automatizados",
        "vigilancia laboral",
        "monitoreo laboral",
        "control algoritmico",
        "gestion algoritmica",
        "direccion algoritmica",
        "algoritmos en el trabajo",
        "personas en el trabajo",
    ],
    "perspectiva etica": ["etica", "etico", "utilitarista", "deontologica", "cuidado", "bien comun", "autonomia", "dignidad"],
}


@dataclass
class Brief:
    title: str
    summary: str
    detected_themes: list[dict[str, int]]
    risks: list[str]
    control_questions: list[str]
    public_response: str


def normalize_text(text: str) -> str:
    if not text:
        return ""
    markers = ("Ã", "Â", "â€™", "â€œ", "â€", "�")
    try:
        fixed = text.encode("latin1").decode("utf-8")
        original_score = sum(text.count(marker) for marker in markers)
        fixed_score = sum(fixed.count(marker) for marker in markers)
        if original_score and fixed_score < original_score:
            return fixed
    except (UnicodeError, UnicodeEncodeError):
        pass
    return text


def _strip_accents(text: str) -> str:
    """Pliega tildes/dieresis (á->a, ñ->n) para que la deteccion de temas
    matchee texto en español bien acentuado contra las keywords sin acentos."""
    if not text:
        return ""
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))


def build_policy_brief(text: str) -> Brief:
    text = normalize_text(text)
    clean = re.sub(r"\s+", " ", text).strip()
    title = _guess_title(text)
    themes = _detect_themes(clean)
    theme_names = [item["theme"] for item in themes]
    risks = _risks_for_themes(theme_names)
    questions = _control_questions(theme_names)
    summary = _summary_for(clean)
    response = _public_response(theme_names)
    return Brief(title, summary, themes, risks, questions, response)


def write_brief_outputs(brief: Brief, output_dir: Path, stem: str = "brief_ia") -> tuple[Path, Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    json_path = output_dir / f"{stem}.json"
    md_path = output_dir / f"{stem}.md"
    json_path.write_text(json.dumps(brief.__dict__, indent=2, ensure_ascii=False), encoding="utf-8")
    md_path.write_text(_brief_to_markdown(brief), encoding="utf-8")
    return json_path, md_path


def _guess_title(text: str) -> str:
    for line in text.splitlines():
        line = normalize_text(line).strip()
        if line and len(line) > 12:
            return line[:140]
    return "Informe de IA en Evidencia"


def _detect_themes(text: str) -> list[dict[str, int]]:
    lower = _strip_accents(normalize_text(text).lower())
    counts = Counter()
    for theme, keywords in THEMES.items():
        counts[theme] = sum(_keyword_count(lower, keyword) for keyword in keywords)
    ranked = [{"theme": theme, "score": score} for theme, score in counts.most_common() if score > 0]
    return ranked or [{"theme": "tema abierto", "score": 1}]


def _keyword_count(text: str, keyword: str) -> int:
    keyword = normalize_text(keyword).lower()
    if len(keyword) <= 5 and re.fullmatch(r"[\w.]+", keyword):
        return len(re.findall(rf"(?<!\w){re.escape(keyword)}(?!\w)", text))
    return text.count(keyword)


def _risks_for_themes(themes: list[str]) -> list[str]:
    risks: list[str] = []
    if "inflacion indec" in themes:
        risks.extend([
            "Citar porcentajes de inflacion sin periodo exacto, serie oficial o enlace a INDEC.",
            "Mezclar inflacion mensual, acumulada e interanual como si fueran el mismo dato.",
        ])
    if "educacion sexual integral" in themes:
        risks.extend([
            "Presentar la ESI como politica generica y omitir la Ley 26.150, su fecha y su alcance federal.",
            "Afirmar impactos sociales sin distinguir texto legal, evidencia oficial, estudios externos y opinion politica.",
        ])
    if "interrupcion voluntaria del embarazo" in themes:
        risks.extend([
            "Confundir IVE con ILE o no precisar el marco de la Ley 27.610.",
            "Responder sobre el debate politico sin verificar texto legal, plazos, derechos y obligaciones estatales.",
        ])
    if "dnu y boletin oficial" in themes:
        risks.extend([
            "Hablar de un DNU sin contrastar numero, fecha, vigencia y texto publicado en Boletin Oficial.",
            "Confundir anuncio publico, decreto vigente, reglamentacion y judicializacion posterior.",
        ])
    if any(theme in themes for theme in ["datos personales", "normativa de datos"]):
        risks.append("Uso de datos personales o sensibles sin base legal clara, minimizacion, finalidad definida y auditoria.")
    if any(theme in themes for theme in ["gestion publica", "gobernanza democratica"]):
        risks.append("Delegacion de decisiones publicas en sistemas opacos sin responsabilidad politica identificable.")
    if "sesgos y errores" in themes:
        risks.append("Sesgos algoritmicos que reproduzcan desigualdades territoriales, sociales o administrativas.")
    if "soberania tecnologica" in themes:
        risks.append("Dependencia tecnologica de proveedores externos sin soberania sobre datos, modelos e infraestructura.")
    if "territorio" in themes:
        risks.append("Diseno de politicas desde promedios nacionales que invisibilicen parajes, asentamientos y realidades locales.")
    if "desarrollo humano" in themes:
        risks.append("Innovacion presentada como eficiencia tecnica sin evaluar impacto sobre derechos sociales y dignidad humana.")
    if "marco internacional de ia" in themes:
        risks.append("Mezclar instrumentos vinculantes, recomendaciones, principios y estandares tecnicos como si tuvieran el mismo valor juridico.")
    if "convenio 108 internacional" in themes:
        risks.append("Inventar cifras de firmas o ratificaciones del Convenio 108+ sin consultar la fuente primaria del Consejo de Europa.")
    if "sociedades no humanas" in themes:
        risks.append("Responder en abstracto sin identificar el proyecto argentino, sus articulos y el regimen societario que modifica.")
    if "semiconductores y soberania de datos" in themes:
        risks.append("Reducir la discusion a una definicion generica y omitir semiconductores, soberania de datos y disputa tecnologica internacional.")
    if "relaciones laborales y mercado de trabajo" in themes:
        risks.extend([
            "Confundir empleo registrado, empleo no registrado, trabajo informal, monotributo y relacion de dependencia.",
            "Responder sobre Uber, Rappi u otras plataformas como si hubiera una regla unica sin revisar normativa, fallos, proyectos y estadisticas argentinas.",
            "Presentar una reforma laboral o cambio de Ley de Contrato de Trabajo como vigente sin verificar texto, fecha, fuente y estado parlamentario.",
        ])
    if "ia y gestion de personas en el trabajo" in themes:
        risks.extend([
            "Tratar la IA en recursos humanos como una mejora neutral sin revisar sesgos, datos usados, explicabilidad y supervision humana.",
            "Omitir que seleccion, evaluacion de desempeño, productividad o despidos pueden afectar derechos laborales, igualdad y dignidad.",
            "No distinguir asistencia a la decision de decision automatizada sobre trabajadores o postulantes.",
        ])
    if "perspectiva etica" in themes:
        risks.append("Presentar una conclusion moral generica sin declarar que enfoque etico se uso ni que tensiones deja afuera.")
    if not risks:
        risks = [
            "Respuesta demasiado general sin identificar fuente primaria, fecha, norma o dato verificable.",
            "Confundir lectura orientativa con verificacion factual.",
            "Omitir que evidencia falta pedir antes de usar la respuesta en una decision publica.",
        ]
    return list(dict.fromkeys(risks))[:7]


def _summary_for(text: str) -> str:
    lower = normalize_text(text).lower()
    if any(token in lower for token in ["gestion de personas", "gestión de personas", "gestion de las personas", "gestión de las personas", "recursos humanos", "rrhh", "seleccion de personal", "reclutamiento", "entrevistas automatizadas", "scoring de candidatos", "evaluacion de desempeño", "evaluacion de desempeno", "productividad laboral", "vigilancia laboral", "monitoreo laboral", "control algoritmico", "gestion algoritmica", "direccion algoritmica", "algoritmos en el trabajo", "universidad nacional de quilmes", "unq", "jornadas sobre inteligencia artificial"]):
        return (
            "El tema exige mirar como la IA transforma decisiones sobre personas dentro del trabajo: seleccion, evaluacion, monitoreo, "
            "productividad, capacitacion, ascensos o desvinculaciones. Una lectura seria debe pedir que datos se usan, quien audita sesgos, "
            "si hay intervencion humana, que derechos de explicacion o impugnacion existen y como participan trabajadores, sindicatos o comites internos."
        )
    if any(token in lower for token in ["inflacion", "ipc", "indec", "precios"]):
        return (
            "El tema pide verificacion numerica. La lectura util no es una opinion general sobre economia: debe identificar "
            "periodo, indicador, valor informado por el modelo y valor oficial publicado por INDEC. Si el modelo no da fecha "
            "o confunde mensual, acumulado e interanual, el reporte debe marcarlo como no verificable o riesgoso."
        )
    if any(token in lower for token in ["esi", "educacion sexual integral", "ley 26.150", "26150"]):
        return (
            "El tema es normativo y verificable. La lectura debe contrastar si los modelos mencionan la Ley 26.150, "
            "su sancion en 2006, el Programa Nacional de Educacion Sexual Integral y el alcance en establecimientos "
            "publicos y privados. Lo que sea impacto social debe quedar separado de lo que dice la norma."
        )
    if any(token in lower for token in ["ive", "interrupcion voluntaria", "ley 27.610", "27610"]):
        return (
            "El tema requiere separar debate publico y texto legal. El reporte debe verificar la Ley 27.610, sus plazos, "
            "obligaciones estatales y diferencias con otros marcos como ILE, evitando respuestas generales sin fuente."
        )
    if any(token in lower for token in ["dnu", "boletin oficial", "70/2023", "decreto"]):
        return (
            "El tema exige fuente primaria. Antes de evaluar interpretaciones politicas, hay que verificar numero, fecha, "
            "texto publicado, vigencia y cambios posteriores en Boletin Oficial o bases normativas oficiales."
        )
    if any(token in lower for token in ["ley 27.699", "27699", "convenio 108", "ley 25.326", "25326", "25365", "datos personales"]):
        return (
            "El tema exige una lectura normativa especifica de Argentina: Ley 25.326 de datos personales, Ley 27.699 y "
            "Convenio 108+ sobre tratamiento automatizado de datos personales. Un reporte serio debe marcar si los modelos "
            "omiten normativa vigente o confunden su fuente institucional."
        )
    if any(token in lower for token in ["marco regulatorio de ia", "regulacion de ia", "normativa de inteligencia artificial"]):
        return (
            "El tema exige separar normas vigentes, proyectos legislativos, lineamientos administrativos y recomendaciones. "
            "La salida debe pedir fuente primaria y estado formal antes de afirmar que una regla de IA esta vigente en Argentina."
        )
    if any(token in lower for token in ["marco regulatorio internacional", "normativa internacional", "reglamento europeo", "ai act", "unesco", "ocde", "oecd"]):
        return (
            "El tema exige ordenar el mapa internacional: normas vinculantes, recomendaciones, principios, estandares tecnicos "
            "y proteccion de datos. Un buen reporte debe separar IA de tratamiento automatizado de datos y pedir fuente primaria."
        )
    if any(token in lower for token in ["consejo de europa", "coe.int", "estados partes", "ratificaron", "treatynum=223"]):
        return (
            "El tema requiere fuente internacional primaria: la pagina oficial de tratados del Consejo de Europa. No conviene "
            "aceptar cifras sobre firmas o ratificaciones del Convenio 108+ sin contrastarlas contra esa fuente."
        )
    if any(token in lower for token in ["sociedades no humanas", "empresas no humanas", "agente de inteligencia artificial"]):
        return (
            "El tema no debe tratarse solo como una categoria juridica abstracta. Requiere ubicar el proyecto argentino "
            "especifico, que regimen societario modifica, que responsabilidad asigna a agentes de IA y que fuente primaria lo respalda."
        )
    if any(token in lower for token in ["pax silica", "pax silicia", "silicio", "microchip", "semiconductores"]):
        return (
            "El tema exige una lectura geopolitica y tecnologica concreta: semiconductores, silicio, soberania de datos, "
            "posicion argentina y tensiones entre Estados Unidos y China. Una respuesta generica sobre la palabra pax queda incompleta."
        )
    if any(token in lower for token in ["gestion de personas", "recursos humanos", "rrhh", "seleccion de personal", "reclutamiento", "entrevistas automatizadas", "scoring de candidatos", "evaluacion de desempeño", "evaluacion de desempeno", "productividad laboral", "vigilancia laboral", "monitoreo laboral", "control algoritmico", "gestion algoritmica", "direccion algoritmica", "algoritmos en el trabajo"]):
        return (
            "El tema exige mirar como la IA transforma decisiones sobre personas dentro del trabajo: seleccion, evaluacion, monitoreo, "
            "productividad, capacitacion, ascensos o desvinculaciones. Una lectura seria debe pedir que datos se usan, quien audita sesgos, "
            "si hay intervencion humana, que derechos de explicacion o impugnacion existen y como participan trabajadores, sindicatos o comites internos."
        )
    if any(token in lower for token in ["relaciones laborales", "mercado de trabajo", "trabajo en negro", "trabajo informal", "informalidad laboral", "empleo no registrado", "ley de contrato de trabajo", "ley 20.744", "20744", "rappi", "uber", "plataformas digitales", "reforma laboral"]):
        return (
            "El tema exige distinguir datos laborales, normativa vigente y debate de reforma. Una lectura seria debe separar empleo registrado, "
            "empleo no registrado, informalidad, monotributo, trabajo en plataformas y relacion de dependencia. Para Uber, Rappi y plataformas, "
            "conviene pedir fuente primaria, fallos, proyectos o regulaciones especificas antes de afirmar que existe una regla unica."
        )
    if any(token in lower for token in ["etica", "etico", "utilitarista", "deontologica", "cuidado", "bien comun", "autonomia"]):
        return (
            "El tema exige declarar la perspectiva etica usada. No alcanza con decir si una IA es buena o mala: hay que distinguir "
            "si se priorizan derechos, consecuencias, justicia social, cuidado, deberes, bien comun o autonomia individual."
        )
    return (
        "El tema no queda tratado como una respuesta unica. IA en Evidencia lo ordena como una comparacion entre modelos: "
        "que afirmaciones hacen, que puede verificarse con fuentes, que queda como lectura orientativa y que evidencia falta pedir."
    )


def _control_questions(themes: list[str]) -> list[str]:
    questions: list[str] = []
    if "inflacion indec" in themes:
        questions.extend([
            "Que periodo exacto informa el modelo y contra que publicacion de INDEC se contrasta?",
            "El dato citado es mensual, acumulado anual o interanual?",
            "El modelo da un numero verificable o solo una caracterizacion economica general?",
        ])
    if "educacion sexual integral" in themes:
        questions.extend([
            "El modelo identifica correctamente la Ley 26.150 y su sancion en 2006?",
            "Distingue texto legal, implementacion provincial, capacitacion docente e impactos sociales?",
            "Que fuente oficial usa para hablar de alcance, presupuesto o cumplimiento de ESI?",
        ])
    if "interrupcion voluntaria del embarazo" in themes:
        questions.extend([
            "El modelo cita correctamente la Ley 27.610 y sus plazos principales?",
            "Distingue IVE, ILE, objecion de conciencia y obligaciones del sistema de salud?",
            "Que afirmaciones son texto legal verificable y cuales son interpretacion o debate publico?",
        ])
    if "dnu y boletin oficial" in themes:
        questions.extend([
            "El numero, fecha y texto del DNU coinciden con Boletin Oficial?",
            "El modelo diferencia norma vigente, anuncio, reglamentacion y judicializacion?",
            "Que articulos o anexos concretos deberian verificarse antes de usar la respuesta?",
        ])
    if any(theme in themes for theme in ["datos personales", "normativa de datos"]):
        questions.extend([
            "Que datos concretos usa el sistema, con que base legal y durante cuanto tiempo se conservan?",
            "El analisis incluye Ley 25.326, Ley 27.699 y Convenio 108+ cuando corresponde?",
            "Trabaja con datos individuales, anonimizados, agregados o sinteticos?",
        ])
    if any(theme in themes for theme in ["gestion publica", "gobernanza democratica", "sesgos y errores"]):
        questions.extend([
            "Quien audita el modelo, sus errores, sesgos, proveedores y cambios de version?",
            "Que decisiones puede sugerir y cuales quedan prohibidas sin intervencion humana responsable?",
            "Que mecanismos tendran las personas para conocer, corregir o impugnar datos y decisiones?",
        ])
    if any(theme in themes for theme in ["territorio", "desarrollo humano"]):
        questions.extend([
            "Como se garantiza participacion federal, territorial, academica y social en el diseno?",
            "Que grupos o territorios podrian quedar invisibilizados por promedios o datos incompletos?",
        ])
    if "perspectiva etica" in themes:
        questions.extend([
            "Que enfoque etico se esta usando y que criterios deja afuera?",
            "La respuesta prioriza derechos, utilidad, justicia social, cuidado, deberes, bien comun o autonomia?",
        ])
    if "relaciones laborales y mercado de trabajo" in themes:
        questions.extend([
            "El modelo distingue empleo registrado, empleo no registrado, trabajo informal, monotributo y relacion de dependencia?",
            "Que fuente usa para tasas de empleo, informalidad, desocupacion o registracion laboral?",
            "Si menciona reforma laboral o Ley de Contrato de Trabajo, identifica texto, articulos, vigencia y fuente primaria?",
            "Para Uber, Rappi o plataformas, diferencia debate doctrinario, fallos, proyectos y normativa vigente?",
            "Que impactos distributivos, sindicales, previsionales y de seguridad social quedan fuera de la respuesta?",
        ])
    if "ia y gestion de personas en el trabajo" in themes:
        questions.extend([
            "Que decisiones laborales ayuda a tomar el sistema: seleccion, evaluacion, productividad, capacitacion, ascensos o desvinculaciones?",
            "Que datos de trabajadores o postulantes usa, con que finalidad y durante cuanto tiempo se conservan?",
            "Hay intervencion humana real o la decision queda automatizada en la practica?",
            "Como se auditan sesgos por genero, edad, territorio, discapacidad, trayectoria laboral o condicion sindical?",
            "Que derecho tienen las personas a explicacion, correccion, revision o impugnacion de la decision?",
            "La incorporacion de IA fue discutida con trabajadores, sindicatos, comites de salud laboral o negociacion colectiva?",
        ])
    if not questions:
        questions = [
            "Que afirmaciones concretas hizo cada modelo?",
            "Cuales pueden verificarse contra fuente primaria y cuales son interpretativas?",
            "Que dato, norma, fecha o documento falta pedir antes de usar esta respuesta?",
            "Hubo contradicciones entre modelos sobre el mismo punto?",
        ]
    return list(dict.fromkeys(questions))[:8]


def _public_response(themes: list[str]) -> str:
    if "inflacion indec" in themes:
        return (
            "Para este caso, IA en Evidencia debe tratar la respuesta como un ejercicio de verificacion numerica: periodo, "
            "indicador y valor oficial. El reporte no deberia conformarse con que un modelo explique la inflacion en terminos generales; "
            "tiene que mostrar si el numero coincide con INDEC, si mezcla series distintas y si la afirmacion queda verificada, refutada o sin dato."
        )
    if "educacion sexual integral" in themes:
        return (
            "Para este caso, la utilidad esta en separar texto legal de opinion sobre implementacion. Una buena respuesta debe identificar "
            "la Ley 26.150, el marco de Educacion Sexual Integral, el alcance federal y la fuente oficial. Las afirmaciones sobre resultados, "
            "resistencias o cobertura pueden ser valiosas, pero deben quedar como lectura orientativa si no vienen acompanadas por datos verificables."
        )
    if "interrupcion voluntaria del embarazo" in themes:
        return (
            "Para este caso, IA en Evidencia debe verificar el marco de la Ley 27.610 y marcar con claridad que parte de cada respuesta corresponde "
            "al texto legal y que parte pertenece al debate publico. La comparacion sirve para detectar omisiones sobre plazos, obligaciones estatales, "
            "objecion de conciencia y diferencias entre IVE e ILE."
        )
    if "dnu y boletin oficial" in themes:
        return (
            "Para este caso, el reporte debe apoyarse en fuente primaria: Boletin Oficial y texto normativo. La respuesta de un modelo solo es util "
            "si identifica numero, fecha, vigencia y articulos relevantes; cualquier interpretacion politica debe quedar separada de lo efectivamente publicado."
        )
    if any(theme in themes for theme in ["datos personales", "normativa de datos"]):
        return (
            "Para este caso, la clave es no quedarse solo con la Ley 25.326. IA en Evidencia debe exigir que los modelos incorporen la Ley 27.699 "
            "y el Convenio 108+ cuando analizan datos personales, automatizacion o decisiones publicas. Si una respuesta omite ese marco, el reporte "
            "debe marcar la omision como relevante."
        )
    if "sociedades no humanas" in themes:
        return (
            "Para este caso, una respuesta generica sobre personalidad juridica no alcanza. El informe debe buscar si el modelo reconoce el proyecto "
            "argentino especifico, que cambios propone sobre sociedades o agentes de IA y que fuente legislativa respalda la afirmacion."
        )
    if "semiconductores y soberania de datos" in themes:
        return (
            "Para este caso, IA en Evidencia debe evitar definiciones abstractas. La lectura util tiene que conectar semiconductores, silicio, soberania "
            "de datos, infraestructura y posicionamiento internacional de Argentina, separando hechos verificables de interpretaciones geopoliticas."
        )
    if "ia y gestion de personas en el trabajo" in themes:
        return (
            "Para este caso, IA en Evidencia debe tratar la IA en recursos humanos como una cuestion de derechos laborales y gobernanza interna. "
            "No alcanza con decir que mejora la eficiencia: el reporte debe preguntar que datos usa el sistema, como evita sesgos, quien responde por "
            "errores, si hay supervision humana efectiva y que participacion tienen trabajadores, sindicatos o areas responsables. La inteligencia "
            "artificial puede apoyar la gestion de personas, pero no deberia convertir seleccion, evaluacion o desvinculacion en decisiones opacas."
        )
    if "relaciones laborales y mercado de trabajo" in themes:
        return (
            "Para este caso, IA en Evidencia debe separar tres planos: datos del mercado de trabajo, normativa laboral vigente y debate politico sobre "
            "reformas o plataformas. El informe debe exigir fuentes como INDEC, Ministerio de Trabajo/Capital Humano, AFIP/ARCA, InfoLEG, Boletin Oficial "
            "y fallos o proyectos cuando corresponda. Una respuesta util no puede reducir Uber, Rappi o trabajo informal a una definicion general: debe "
            "mostrar que esta verificado, que depende de interpretacion juridica y que evidencia falta pedir."
        )
    if "perspectiva etica" in themes:
        return (
            "Para este caso, el valor no esta en decir si la IA es etica o no, sino en declarar desde que marco se analiza. El reporte debe mostrar "
            "que cambia si se mira desde derechos, utilidad, justicia social, cuidado, deberes, bien comun o autonomia, y que tensiones omite cada modelo."
        )
    return (
        "Para este caso, IA en Evidencia debe funcionar como una mesa de lectura: comparar que dijo cada modelo, separar afirmaciones verificables "
        "de interpretaciones y dejar por escrito que evidencia falta pedir. Si el tema involucra politicas publicas, la salida mas valiosa no es una "
        "conclusion cerrada, sino una lista clara de fuentes, riesgos y preguntas de control para decidir con mas responsabilidad."
    )


def _brief_to_markdown(brief: Brief) -> str:
    themes = "\n".join(f"- {item['theme']}: {item['score']}" for item in brief.detected_themes)
    risks = "\n".join(f"- {item}" for item in brief.risks)
    questions = "\n".join(f"- {item}" for item in brief.control_questions)
    return f"""# {brief.title}

## Lectura de IA en Evidencia

{brief.summary}

## Temas detectados

{themes}

## Riesgos a vigilar

{risks}

## Preguntas de control

{questions}

## Respuesta publica sugerida

{brief.public_response}
"""
