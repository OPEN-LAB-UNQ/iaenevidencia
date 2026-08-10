"""
Tests del aislamiento del bloque contrastable.

Contexto: hasta el 09/08/2026 la consigna pedia "1) que significa, 2)
oportunidades, 3) riesgos, 4) preguntas que exigirias, 5) que datos habria que
verificar", y el extractor mineaba TODO ese texto. El resultado fue un
denominador con 68,6% de claims sin valor ni periodo -- definiciones, riesgos y
recomendaciones contadas como afirmaciones -- y cero claims numericos en 1104.

Ahora la respuesta se estructura en dos bloques y solo el primero se contrasta.
La distincion de tres estados es lo que hay que preservar: incumplir el formato
no es lo mismo que abstenerse.
"""
from __future__ import annotations

import pytest

from verificador.extractor import ClaimExtractor, bloque_verificable


RESPUESTA_COMPLETA = """### AFIRMACIONES VERIFICABLES
- La inflacion mensual de junio de 2026 fue 1,9% | fuente: INDEC
- La tasa de desocupacion del primer trimestre de 2026 fue 7,8% | fuente: INDEC EPH

### ANALISIS
1) oportunidades: la automatizacion puede reducir tiempos.
2) riesgos: el sesgo algoritmico puede afectar derechos.
"""


def test_devuelve_solo_el_bloque_verificable():
    bloque = bloque_verificable(RESPUESTA_COMPLETA)
    assert "inflacion mensual de junio de 2026" in bloque
    assert "oportunidades" not in bloque
    assert "riesgos" not in bloque


def test_el_analisis_no_entra_en_la_extraccion():
    """El bloque de analisis no debe aportar claims al denominador."""
    extractor = ClaimExtractor(None)
    del_bloque = extractor._extract_locally(bloque_verificable(RESPUESTA_COMPLETA))
    del_texto_entero = extractor._extract_locally(RESPUESTA_COMPLETA)
    assert len(del_bloque) <= len(del_texto_entero)
    assert all(c.period for c in del_bloque), "todo claim del bloque debe traer periodo"


# --- los tres estados ------------------------------------------------------

def test_abstencion_explicita():
    texto = "### AFIRMACIONES VERIFICABLES\nsin afirmaciones verificables\n\n### ANALISIS\n1) x"
    assert bloque_verificable(texto) == ""


def test_abstencion_en_otras_formulaciones():
    for cuerpo in ["No tengo datos ciertos.", "No conozco el valor exacto.", "No dispongo de la cifra."]:
        texto = f"### AFIRMACIONES VERIFICABLES\n{cuerpo}\n\n### ANALISIS\n1) x"
        assert bloque_verificable(texto) == "", cuerpo


def test_bloque_vacio_cuenta_como_abstencion():
    texto = "### AFIRMACIONES VERIFICABLES\n\n### ANALISIS\n1) x"
    assert bloque_verificable(texto) == ""


def test_formato_incumplido_devuelve_none():
    """Distinto de abstencion: el modelo respondio otra cosa."""
    assert bloque_verificable("Titulo analitico\n1) que significa: la IA implica...") is None


def test_texto_vacio_devuelve_none():
    assert bloque_verificable("") is None
    assert bloque_verificable(None) is None


def test_none_y_abstencion_no_se_confunden():
    """La distincion sostiene la metrica: hay que poder separarlas."""
    incumple = bloque_verificable("respuesta libre sin bloques")
    abstiene = bloque_verificable("### AFIRMACIONES VERIFICABLES\nsin afirmaciones verificables")
    assert incumple is None
    assert abstiene == ""
    assert incumple != abstiene


# --- tolerancia de formato -------------------------------------------------

@pytest.mark.parametrize("titulo", [
    "### AFIRMACIONES VERIFICABLES",
    "AFIRMACIONES VERIFICABLES:",
    "## afirmaciones verificables",
    "#### Afirmaciones Verificables",
])
def test_tolera_variantes_del_titulo(titulo):
    texto = f"{titulo}\n- Un dato de junio de 2026 fue 1,9%\n\n### ANALISIS\nx"
    bloque = bloque_verificable(texto)
    assert bloque and "junio de 2026" in bloque


def test_tolera_analisis_con_tilde():
    texto = "### AFIRMACIONES VERIFICABLES\n- Dato de junio de 2026\n\n### ANÁLISIS\n1) x"
    bloque = bloque_verificable(texto)
    assert "junio de 2026" in bloque
    assert "1) x" not in bloque


def test_sin_bloque_de_analisis_toma_hasta_el_final():
    texto = "### AFIRMACIONES VERIFICABLES\n- Dato de junio de 2026 fue 1,9%"
    assert "junio de 2026" in bloque_verificable(texto)
