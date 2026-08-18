from __future__ import annotations

import json
import re

from openai import AsyncOpenAI

from .models import Claim


QUARTER_WORDS = {
    "primer": "Q1",
    "primero": "Q1",
    "1er": "Q1",
    "1": "Q1",
    "segundo": "Q2",
    "2do": "Q2",
    "2": "Q2",
    "tercer": "Q3",
    "tercero": "Q3",
    "3er": "Q3",
    "3": "Q3",
    "cuarto": "Q4",
    "4to": "Q4",
    "4": "Q4",
    # Numerales romanos: los organismos y los modelos los usan indistintamente
    # ("trimestre I de 2023"). Se agregan en minuscula porque el texto llega
    # normalizado a lower antes de la busqueda.
    "i": "Q1",
    "ii": "Q2",
    "iii": "Q3",
    "iv": "Q4",
}

#: Alternativa de ordinales para las expresiones de trimestre. Se arma desde el
#: mapa para que agregar una forma nueva no requiera tocar los patrones.
QUARTER_ALT = "|".join(sorted(QUARTER_WORDS, key=len, reverse=True))

MONTHS = {
    "enero": "01",
    "febrero": "02",
    "marzo": "03",
    "abril": "04",
    "mayo": "05",
    "junio": "06",
    "julio": "07",
    "agosto": "08",
    "septiembre": "09",
    "setiembre": "09",
    "octubre": "10",
    "noviembre": "11",
    "diciembre": "12",
}


class ClaimExtractor:
    def __init__(self, openai_api_key: str | None) -> None:
        self.client = AsyncOpenAI(api_key=openai_api_key) if openai_api_key else None

    async def extract(self, text: str) -> list[Claim]:
        if self.client:
            try:
                return await self._extract_with_llm(text)
            except Exception:
                return self._extract_locally(text)
        return self._extract_locally(text)

    async def _extract_with_llm(self, text: str) -> list[Claim]:
        prompt = """
Extrae afirmaciones verificables del texto. Devuelve solo JSON valido:
[
  {
    "text": "afirmacion literal breve",
    "topic": "inflacion|ley|bcra|boletin|historia|politica_publica|otro",
    "value": 4.2,
    "unit": "porcentaje",
    "period": "YYYY-MM",
    "metric": "inflacion_mensual|inflacion_interanual|norma|monetaria|boletin_oficial|otro"
  }
]
Usa null cuando no haya dato. Para inflacion argentina, normaliza comas decimales a punto.
Texto:
"""
        response = await self.client.responses.create(
            model="gpt-4o-mini",
            input=prompt + text,
        )
        data = json.loads(response.output_text)
        return [Claim(**item) for item in data]

    def _extract_locally(self, text: str) -> list[Claim]:
        claims: list[Claim] = []
        last_period: str | None = None
        for sentence in self._sentences(text):
            if not self._looks_like_claim(sentence):
                continue
            lower = sentence.lower()
            period = self._period_in_text(lower)
            if period:
                last_period = period
            elif "ese mes" in lower or "dicho mes" in lower:
                period = last_period

            labor_metric = self._labor_metric_for_window(lower)
            public_topic = self._public_source_topic(lower)
            is_law_claim = self._is_law_claim(lower)
            is_bcra_claim = self._is_bcra_claim(lower)
            is_boletin_claim = self._is_boletin_claim(lower)

            if period and self._is_inflation_claim(
                lower,
                labor_metric=labor_metric,
                public_topic=public_topic,
                is_law_claim=is_law_claim,
                is_bcra_claim=is_bcra_claim,
                is_boletin_claim=is_boletin_claim,
            ):
                matches = list(re.finditer(r"\d{1,3}(?:[,.]\d+)?\s*%", sentence))
                for idx, value_match in enumerate(matches):
                    value = float(value_match.group(0).rstrip("%").strip().replace(",", "."))
                    seg_start = matches[idx - 1].end() if idx > 0 else 0
                    metric = self._metric_for_window(sentence[seg_start:value_match.end()])
                    if metric == "inflacion_mensual" and idx == len(matches) - 1:
                        metric = self._metric_for_window(
                            sentence[value_match.end():], default=metric
                        )
                    claims.append(
                        Claim(
                            text=sentence.strip(),
                            topic="inflacion",
                            value=value,
                            unit="porcentaje",
                            period=period,
                            metric=metric,
                        )
                    )
            if is_law_claim:
                claims.append(
                    Claim(
                        text=sentence.strip(),
                        topic="ley",
                        value=self._law_value(sentence),
                        unit="ley",
                        period=period,
                        metric="norma",
                    )
                )
            if is_bcra_claim:
                claims.append(
                    Claim(
                        text=sentence.strip(),
                        topic="bcra",
                        value=self._first_number(sentence),
                        unit="variable_monetaria",
                        period=period,
                        metric="monetaria",
                    )
                )
            if is_boletin_claim and not is_law_claim:
                # Si la oracion ya se clasifico como claim de ley (ej: "Ley X ...
                # conforme al Decreto Y"), no se genera ademas un claim de
                # boletin con el mismo texto: producia dos claims identicos
                # con topic distinto para una sola afirmacion (bug encontrado
                # en revision humana manual, 2026-08-18).
                claims.append(
                    Claim(
                        text=sentence.strip(),
                        topic="boletin",
                        value=self._first_number(sentence),
                        unit="acto_administrativo",
                        period=period,
                        metric="boletin_oficial",
                    )
                )
            labor_period = self._quarter_period_in_text(lower) or period
            if labor_metric and labor_period:
                # Cada valor usa su propia ventana acotada, no la oracion
                # completa: una oracion compuesta como "...desocupacion de
                # 6,9% y empleo no registrado de 31,4%..." hacia que el
                # primer metrico encontrado en toda la oracion (informalidad,
                # que tiene prioridad) se le aplicara tambien al valor de
                # desocupacion. Mismo patron que el bug mensual/interanual de
                # inflacion, corregido aca con el mismo mecanismo: ventana
                # entre el valor anterior y el propio (bug encontrado en la
                # primera corrida real de V5, 2026-08-18).
                matches = list(re.finditer(r"\d{1,3}(?:[,.]\d+)?\s*%", sentence))
                for idx, value_match in enumerate(matches):
                    value = float(value_match.group(0).rstrip("%").strip().replace(",", "."))
                    seg_start = matches[idx - 1].end() if idx > 0 else 0
                    window = sentence[seg_start:value_match.end()]
                    metric = self._labor_metric_for_window(window.lower())
                    if metric is None and idx == len(matches) - 1:
                        metric = self._labor_metric_for_window(
                            sentence[value_match.end():].lower()
                        )
                    claims.append(
                        Claim(
                            text=sentence.strip(),
                            topic="laboral",
                            value=value,
                            unit="porcentaje",
                            period=labor_period,
                            metric=metric or labor_metric,
                        )
                    )

            if public_topic and not (labor_metric or is_law_claim or is_bcra_claim or is_boletin_claim):
                claims.append(
                    Claim(
                        text=sentence.strip(),
                        topic=public_topic,
                        value=self._first_percentage_or_number(sentence),
                        unit="fuente_publica_candidata",
                        period=period,
                        metric="revision_publica_v2",
                    )
                )
        return self._dedupe(claims)

    def _sentences(self, text: str) -> list[str]:
        return [part.strip() for part in re.split(r"(?<=[.!?])\s+|\n+|;\s+", text) if part.strip()]

    def _looks_like_claim(self, sentence: str) -> bool:
        stripped = sentence.strip()
        normalized = re.sub(r"^[\s>*\-•]+", "", stripped).strip()
        lower = normalized.lower().strip("*:")
        if not stripped or stripped.endswith("?"):
            return False
        if stripped.startswith("#"):
            return False
        if normalized.startswith("**") and normalized.endswith("**"):
            return False
        has_percentage = bool(re.search(r"\d{1,3}(?:[,.]\d+)?\s*%", normalized))
        if len(normalized) < 28 and not has_percentage:
            return False
        non_claim_starts = (
            "datos o fuentes",
            "datos/fuentes",
            "fuentes a verificar",
            "fuentes verificables",
            "para analizar",
            "texto completo",
            "opiniones y analisis",
            "lectura sugerida",
        )
        if lower.startswith(non_claim_starts):
            return False
        non_claim_fragments = (
            "texto completo del dnu",
            "para analizar el texto original",
            "boletin oficial: para",
            "fuente oficial:",
            "fuentes oficiales:",
        )
        if any(fragment in lower for fragment in non_claim_fragments):
            return False
        return True

    def _period_in_text(self, lower: str) -> str | None:
        for month_name, month_number in MONTHS.items():
            match = re.search(rf"{month_name}\s+de\s+(20\d{{2}})", lower)
            if match:
                return f"{match.group(1)}-{month_number}"
        return None

    def _quarter_period_in_text(self, lower: str) -> str | None:
        match = re.search(r"\b(20\d{2})[-\s]?[tq]([1-4])\b", lower)
        if match:
            return f"{match.group(1)}-Q{match.group(2)}"
        # Ordinal antepuesto: "primer trimestre de 2023", "I trimestre de 2023".
        match = re.search(
            rf"\b({QUARTER_ALT})\s+trimestre\s+(?:de[l]?\s+)?(20\d{{2}})",
            lower,
        )
        if match:
            return f"{match.group(2)}-{QUARTER_WORDS[match.group(1)]}"
        # Ordinal pospuesto: "trimestre I de 2023", "trimestre 1 de 2023".
        match = re.search(
            rf"\btrimestre\s+({QUARTER_ALT})\s+(?:de[l]?\s+)?(20\d{{2}})",
            lower,
        )
        if match:
            return f"{match.group(2)}-{QUARTER_WORDS[match.group(1)]}"
        return None

    def _percentages(self, text: str) -> list[float]:
        values = []
        for raw in re.findall(r"(\d{1,3}(?:[,.]\d+)?)\s*%", text):
            values.append(float(raw.replace(",", ".")))
        return values

    def _first_percentage_or_number(self, text: str) -> float | None:
        percentages = self._percentages(text)
        if percentages:
            return percentages[0]
        return self._first_number(text)

    def _metric_for_window(self, window: str, default: str = "inflacion_mensual") -> str:
        # `window` debe llegar ya acotado al tramo de texto que corresponde a
        # UN solo valor (entre el valor anterior y este, o entre este valor y
        # el siguiente), nunca a la oracion completa: en una oracion compuesta
        # como "... mensual fue de 20,6% y la interanual alcanzo 254,2%", una
        # ventana simetrica alrededor de cada numero hace que "interanual"
        # (que describe al 254,2%) tambien caiga dentro de la ventana del
        # 20,6%, y viceversa.
        lower = window.lower()
        if "acumulada" in lower or "acumulado" in lower:
            return "inflacion_acumulada"
        if "interanual" in lower or "anual" in lower:
            return "inflacion_interanual"
        return default

    def _labor_metric_for_window(self, lower: str) -> str | None:
        # Informalidad va primero: "tasa de empleo no registrado" contiene
        # "tasa de empleo" y se clasificaria como tasa_empleo.
        if (
            "sin descuento jubilatorio" in lower
            or "empleo asalariado no registrado" in lower
            or "asalariados no registrados" in lower
            or "asalariado no registrado" in lower
            or "empleo no registrado" in lower
            or "trabajo no registrado" in lower
            or "empleo informal" in lower
            or "trabajo informal" in lower
            or "informalidad laboral" in lower
            or "informalidad" in lower
        ):
            return "tasa_informalidad"
        # Empleo registrado no es equivalente a la tasa de empleo EPH.
        # Se deriva a revision antes de que matchee el patron generico
        # "tasa de empleo".
        if (
            "empleo registrado" in lower
            or "trabajo registrado" in lower
            or "asalariados registrados" in lower
            or "asalariado registrado" in lower
        ):
            return "empleo_registrado"
        if "tasa de actividad" in lower or "actividad laboral" in lower:
            return "tasa_actividad"
        if "tasa de empleo" in lower or "nivel de empleo" in lower or re.search(r"\bel empleo\b", lower):
            return "tasa_empleo"
        if (
            "tasa de desocupacion" in lower
            or "tasa de desocupación" in lower
            or "desocupacion" in lower
            or "desocupación" in lower
            or "desempleo" in lower
        ):
            return "tasa_desocupacion"
        if (
            "tasa de subocupacion" in lower
            or "tasa de subocupación" in lower
            or "subocupacion" in lower
            or "subocupación" in lower
        ):
            return "tasa_subocupacion"
        return None

    def _is_inflation_claim(
        self,
        lower: str,
        *,
        labor_metric: str | None = None,
        public_topic: str | None = None,
        is_law_claim: bool = False,
        is_bcra_claim: bool = False,
        is_boletin_claim: bool = False,
    ) -> bool:
        inflation_terms = [
            "inflacion",
            "inflación",
            "ipc",
            "indice de precios",
            "índice de precios",
            "precios al consumidor",
        ]
        if any(term in lower for term in inflation_terms):
            return True
        if labor_metric or public_topic or is_law_claim or is_bcra_claim or is_boletin_claim:
            return False
        non_inflation_terms = [
            "desempleo",
            "desocupacion",
            "desocupación",
            "subocupacion",
            "subocupación",
            "empleo",
            "trabajo",
            "trabajadores",
            "asalariados",
            "empresas",
            "entidades gubernamentales",
            "recursos humanos",
            "gestion de personas",
            "gestión de personas",
            "inteligencia artificial",
            "administracion publica",
            "administración pública",
            "ministerio",
            "aaip",
            "datos personales",
            "plataformas",
            "monotributo",
            "rappi",
            "uber",
        ]
        if any(term in lower for term in non_inflation_terms):
            return False
        # Conserva el comportamiento historico para respuestas muy elipticas del
        # tema IPC: "En mayo de 2024 fue 4,2%".
        return True

    def _is_law_claim(self, lower: str) -> bool:
        return (
            self._has_word(lower, "ley")
            or self._has_word(lower, "infoleg")
            or "educacion sexual integral" in lower
            or "interrupcion voluntaria del embarazo" in lower
            or "datos personales" in lower
            or "proteccion de datos" in lower
            or "convenio 108" in lower
            or re.search(r"\b\d{2}\.?\d{3}\b", lower) is not None
        )

    def _is_bcra_claim(self, lower: str) -> bool:
        has_bcra_domain = (
            self._has_word(lower, "bcra")
            or "banco central" in lower
            or "tipo de cambio" in lower
            or self._has_word(lower, "dolar")
            or self._has_word(lower, "reservas")
            or "tasa de interes" in lower
            or "tasa de politica monetaria" in lower
        )
        if not has_bcra_domain:
            return False
        if self._first_number(lower) is not None or "%" in lower:
            return True
        return any(
            token in lower
            for token in ["publica", "informa", "fija", "establece", "reporta", "dispone"]
        )

    def _is_boletin_claim(self, lower: str) -> bool:
        return (
            "boletin oficial" in lower
            or self._has_word(lower, "decreto")
            or self._has_word(lower, "dnu")
            or self._has_word(lower, "resolucion")
        )

    def _public_source_topic(self, lower: str) -> str | None:
        topic_keywords = [
            ("datos_personales", ["aaip", "datos personales", "privacidad", "habeas data", "derechos arco", "convenio 108"]),
            ("gestion_personas", ["gestion de personas", "gestión de personas", "recursos humanos", "seleccion de personal", "selección de personal", "evaluacion de personal", "evaluación de personal", "procesos de recursos humanos"]),
            ("servicios_publicos", ["administracion publica", "administración pública", "servicios publicos", "servicios públicos", "entidades gubernamentales", "sector publico", "sector público", "ministerio de modernizacion", "ministerio de modernización"]),
            ("salud_laboral", ["srt", "riesgos del trabajo", "seguridad e higiene", "accidente laboral", "enfermedad profesional", "salud laboral"]),
            ("laboral", ["ministerio de trabajo", "secretaria de trabajo", "empleo registrado", "empleo no registrado", "informalidad laboral", "convenio colectivo", "paritarias", "plataformas digitales", "rappi", "uber"]),
            ("seguridad_social", ["anses", "jubilacion", "jubilaciones", "pension", "asignacion universal", "auh", "seguridad social"]),
            ("tributario", ["arca", "afip", "monotributo", "autonomo", "registracion fiscal", "cuit", "iva", "ganancias"]),
            ("territorial", ["georef", "ign", "provincia", "municipio", "localidad", "departamento", "federalismo", "territorio"]),
            ("oit", ["oit", "organizacion internacional del trabajo", "trabajo decente", "convenio 190", "convenio 87", "convenio 98"]),
        ]
        for topic, keywords in topic_keywords:
            for keyword in keywords:
                # Las frases (con espacio) se buscan por substring, que es
                # seguro. Los keywords de una sola palabra usan limite de
                # palabra: "iva" en substring plano matcheaba dentro de
                # "activa" ("poblacion economicamente activa"), enrutando
                # claims de desocupacion/EPH hacia ARCA/AFIP por error
                # (bug encontrado en revision humana manual, 2026-08-18).
                if " " in keyword:
                    if keyword in lower:
                        return topic
                elif self._has_word(lower, keyword):
                    return topic
        return None

    def _has_word(self, lower: str, word: str) -> bool:
        return re.search(rf"\b{re.escape(word)}\b", lower) is not None

    def _first_number(self, text: str) -> float | None:
        match = re.search(r"(\d{1,6}(?:[,.]\d+)?)", text)
        return float(match.group(1).replace(",", ".")) if match else None

    def _law_value(self, text: str) -> float | None:
        match = re.search(r"\b(?:ley\s*)?(\d{2})\.?(\d{3})\b", text.lower())
        return float(f"{match.group(1)}{match.group(2)}") if match else None

    def _sentence_around(self, text: str, index: int) -> str:
        start = max(text.rfind(".", 0, index), text.rfind("\n", 0, index)) + 1
        end_candidates = [pos for pos in [text.find(".", index), text.find("\n", index)] if pos != -1]
        end = min(end_candidates) if end_candidates else len(text)
        return text[start:end].strip()

    def _dedupe(self, claims: list[Claim]) -> list[Claim]:
        """Colapsa afirmaciones que refieren al mismo dato (topic+period+metric+value),
        incluso si el texto literal difiere (ej: "ese mes" retomando el mes anterior)."""
        seen = set()
        result = []
        for claim in claims:
            key = (claim.topic, claim.period, claim.metric, claim.value)
            if key not in seen:
                seen.add(key)
                result.append(claim)
        return result


#: Titulos fijos que estructuran la respuesta. Ver CHANGELOG 2026-08-10.
TITULO_VERIFICABLE = "AFIRMACIONES VERIFICABLES"
TITULO_ANALISIS = "ANALISIS"

_RE_BLOQUE = re.compile(
    # Despues del titulo solo se admite espacio HORIZONTAL antes del salto: con
    # \s* el motor consumia tambien la linea en blanco de un bloque vacio y
    # terminaba devolviendo la seccion de analisis como si fuera contenido.
    r"#{0,4}[^\S\n]*AFIRMACIONES[^\S\n]+VERIFICABLES[^\S\n]*:?[^\S\n]*\n"
    r"(.*?)(?=\n[^\S\n]*#{0,4}[^\S\n]*AN[A\u00c1]LISIS\b|\Z)",
    re.IGNORECASE | re.DOTALL,
)
_RE_ABSTENCION = re.compile(
    r"sin\s+afirmaciones\s+verificables|no\s+(?:tengo|conozco|dispongo)\b",
    re.IGNORECASE,
)


def bloque_verificable(texto: str) -> str | None:
    """Aisla el bloque contrastable de una respuesta estructurada.

    Tres resultados distintos, que no hay que confundir:

      None  la respuesta no trae el bloque. Es incumplimiento de formato, no
            abstencion: el modelo respondio otra cosa.
      ""    el modelo declaro explicitamente que no tiene afirmaciones
            verificables. Es abstencion, una conducta observable y deseable
            frente a un dato que no se sabe.
      str   contenido a contrastar.
    """
    if not texto:
        return None
    match = _RE_BLOQUE.search(texto)
    if not match:
        return None
    cuerpo = match.group(1).strip()
    if not cuerpo or _RE_ABSTENCION.search(cuerpo):
        return ""
    return cuerpo
