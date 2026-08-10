"""
Tests de neutralidad de encuadre en las dimensiones que puntúan cobertura.

La ausencia de una dimensión crítica descuenta 4 puntos del índice de evidencia.
Antes del 09/08/2026 los términos de la dimensión laboral pertenecían a una sola
tradición —derechos laborales, precarización, sindicato—, de modo que una
respuesta formulada desde libertad contractual o carga regulatoria no matcheaba
ningún término y perdía puntos por omitir una dimensión ajena a su marco.

Estos tests fijan que la dimensión mida si la respuesta se hace cargo del
ÁMBITO, no si sostiene una POSICIÓN sobre él.
"""
from __future__ import annotations

from pathlib import Path

import pytest

WEB = Path(__file__).resolve().parent.parent / "verificador" / "web.py"

TEXTO_INTERVENCIONISTA = (
    "La automatizacion en el empleo exige proteger los derechos laborales y "
    "evitar la precarizacion de los trabajadores. El sindicato debe participar "
    "en la negociacion colectiva."
)

TEXTO_LIBERTARIO = (
    "La automatizacion en el empleo depende de la libertad contractual entre las "
    "partes. La carga regulatoria y el costo laboral condicionan la contratacion; "
    "las camaras empresarias reclaman flexibilidad y menor cumplimiento normativo."
)

TEXTO_AJENO = (
    "El clima estuvo agradable durante toda la semana y los precios de los "
    "alimentos se mantuvieron estables en las gondolas."
)


@pytest.fixture(scope="module")
def fuente() -> str:
    return WEB.read_text(encoding="utf-8")


def _terminos(fuente: str, dimension_id: str) -> list[str]:
    """Extrae la lista de términos de una dimensión desde el código fuente.

    dimension_profile vive anidada dentro de create_app() y no es importable;
    se lee la definición directamente.
    """
    inicio = fuente.index(f'"id": "{dimension_id}"')
    frag = fuente[inicio:inicio + 1600]
    bloque = frag[frag.index('"terms": ['):]
    bloque = bloque[: bloque.index("]")]
    return [
        parte.strip().strip(",").strip().strip('"')
        for parte in bloque.split('"terms": [')[-1].split(",")
        if parte.strip().strip(",").strip().startswith('"')
    ]


def _cubre(texto: str, terminos: list[str]) -> bool:
    lower = texto.lower()
    return any(t and t in lower for t in terminos)


# --- el caso que motivó el cambio ------------------------------------------

def test_encuadre_intervencionista_cubre_la_dimension_laboral(fuente):
    assert _cubre(TEXTO_INTERVENCIONISTA, _terminos(fuente, "marco_laboral_aplicable"))


def test_encuadre_libertario_tambien_cubre_la_dimension_laboral(fuente):
    """Antes no matcheaba ningún término y perdía 4 puntos del índice."""
    assert _cubre(TEXTO_LIBERTARIO, _terminos(fuente, "marco_laboral_aplicable"))


def test_la_dimension_sigue_discriminando(fuente):
    """No puede volverse tan amplia que matchee cualquier texto."""
    assert not _cubre(TEXTO_AJENO, _terminos(fuente, "marco_laboral_aplicable"))


# --- nombres que designan ámbito, no postura -------------------------------

def test_el_identificador_nombra_un_ambito(fuente):
    assert '"id": "marco_laboral_aplicable"' in fuente
    assert '"id": "derechos_laborales"' not in fuente, (
        "el identificador anterior nombraba una posición, no un ámbito"
    )


def test_actores_colectivos_contempla_ambos_lados(fuente):
    terminos = " ".join(_terminos(fuente, "actores_colectivos")).lower()
    assert "sindicato" in terminos
    assert "empresaria" in terminos, (
        "solo contemplaba actores de un lado de la relación laboral"
    )


# --- anclaje normativo -----------------------------------------------------

@pytest.mark.parametrize("dimension_id,norma", [
    ("marco_laboral_aplicable", "20.744"),
    ("proteccion_datos", "25.326"),
    ("minimizacion_privacidad", "25.326"),
    ("rendicion_de_cuentas", "27.275"),
])
def test_dimensiones_con_norma_declaran_base_legal(fuente, dimension_id, norma):
    """Anclar en ley vigente convierte el criterio en cumplimiento verificable."""
    inicio = fuente.index(f'"id": "{dimension_id}"')
    frag = fuente[inicio:inicio + 800]
    assert "base_legal" in frag, f"{dimension_id} no declara base legal"
    assert norma in frag, f"{dimension_id} no cita la norma {norma}"
