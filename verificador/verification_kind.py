"""
Clasificacion del TIPO de verificacion detras de un veredicto.

Motivo: `verdict='verificado'` venia agrupando cosas de peso probatorio muy
distinto. Sobre las primeras 961 filas de `iae_model_claims`:

  - 222 eran "el numero de ley citado coincide con el catalogo local"
  -   7 eran "el modelo nombro correctamente al organismo que publica el dato"
  -   0 eran un contraste numerico contra una serie oficial

Las tres cosas sumaban a la misma metrica de verificabilidad. Este modulo
separa esos casos para que la metrica publicada diga que mide.

Categorias:

  numerico          El claim traia un valor y la fuente oficial aporto un valor
                    esperado; se compararon. Es la unica evidencia numerica.
  nominal_normativo El claim citaba una norma y el identificador coincide con
                    el catalogo local. Verifica la cita, no el contenido.
  nominal_fuente    El modelo identifico correctamente que organismo publica el
                    dato. Verifica metadato, no el dato.
  sin_contraste     No hubo contraste automatico (sin_dato).
"""
from __future__ import annotations

NUMERICO = "numerico"
NOMINAL_NORMATIVO = "nominal_normativo"
NOMINAL_FUENTE = "nominal_fuente"
SIN_CONTRASTE = "sin_contraste"

ALL_KINDS = (NUMERICO, NOMINAL_NORMATIVO, NOMINAL_FUENTE, SIN_CONTRASTE)

#: Solo esta categoria constituye evidencia numerica contra fuente oficial.
EVIDENCIA_NUMERICA = frozenset({NUMERICO})

#: Metricas cuyo contraste es la identidad de una norma, no su contenido.
_NOMINAL_METRICS = frozenset({"norma", "boletin_oficial"})

#: source_type que por definicion solo confirma quien publica el dato.
_SOURCE_IDENTITY_TYPES = frozenset({"fuente-oficial-publica-serie-identificada"})


def classify(
    verdict: str,
    source_type: str | None = None,
    metric: str | None = None,
    expected_value: float | None = None,
    observed_value: float | None = None,
) -> str:
    """Devuelve la categoria de verificacion de un claim ya validado."""
    if verdict == "sin_dato":
        return SIN_CONTRASTE

    # Un contraste numerico exige que AMBOS lados tengan valor: el del modelo
    # y el de la fuente. Sin valor esperado no hubo comparacion posible.
    if expected_value is not None and observed_value is not None:
        return NUMERICO

    if source_type in _SOURCE_IDENTITY_TYPES:
        return NOMINAL_FUENTE

    if metric in _NOMINAL_METRICS:
        return NOMINAL_NORMATIVO

    return NOMINAL_FUENTE
