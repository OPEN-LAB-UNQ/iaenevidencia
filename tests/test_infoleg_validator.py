"""
Tests de InfolegValidator, con foco en el falso positivo corregido el 09/08/2026.

Bug original: validate() usaba el PRIMER fact cuyo keyword coincidiera como
referencia. El fact de la Ley 25.326 tiene el keyword generico "datos
personales", asi que cualquier claim que lo mencionara quedaba anclado ahi y
cualquier otra ley citada -- aunque estuviera bien citada y presente en el
mismo catalogo -- salia "refutado".

En la base: Ley 27.699 con 29 verificado y 9 refutado; Ley 20.744 con 23 y 1.
"""
from __future__ import annotations

import pytest

from verificador.models import Claim
from verificador.validators.official_sources import (
    INFOLEG_FACTS,
    InfolegValidator,
    _infoleg_catalog_by_law,
    _infoleg_variant_laws,
)


@pytest.fixture
def validator():
    return InfolegValidator()


def _claim(text: str) -> Claim:
    return Claim(text=text, topic="ley")


# --- regresion del falso positivo ------------------------------------------

def test_ley_catalogada_no_se_refuta_contra_otra_ley(validator):
    """El caso exacto que producia refutaciones falsas."""
    result = validator.validate(
        _claim("La Ley 27.699 sobre tratamiento automatizado de datos personales")
    )
    assert result.verdict == "sin_dato"
    assert result.sin_dato_tipo == "fuente_no_demuestra_claim"
    assert "fuente_no_demuestra_claim" in result.diagnostic_tags


def test_contrato_de_trabajo_en_contexto_de_datos_personales(validator):
    result = validator.validate(
        _claim("La Ley de Contrato de Trabajo N 20.744 y el tratamiento de datos personales")
    )
    assert result.verdict == "verificado"
    assert "20.744" in result.explanation


@pytest.mark.parametrize("numero", ["25.326", "26.150", "27.610", "20.744", "27.699"])
def test_toda_ley_del_catalogo_se_verifica_contra_si_misma(validator, numero):
    result = validator.validate(_claim(f"Se aplica la Ley {numero} en el ambito nacional"))
    assert result.verdict == "verificado"


# --- refutaciones que SI deben conservarse ---------------------------------

def test_variante_erronea_conocida_sigue_refutada(validator):
    """25.365 esta cargada como keyword de 25.326 a proposito."""
    result = validator.validate(_claim("La proteccion de datos se rige por la Ley 25.365"))
    assert result.verdict == "refutado"
    assert "25.326" in result.explanation


# --- ley desconocida: sin_dato, no refutado --------------------------------

def test_ley_fuera_del_catalogo_no_se_refuta(validator):
    """El catalogo local es inicial: no estar cargada no prueba que sea falsa."""
    result = validator.validate(_claim("Relevancia de la Ley 27.798 sobre datos personales"))
    assert result.verdict == "sin_dato"
    assert result.requires_human_review is True
    assert result.sin_dato_tipo == "norma_fuera_de_catalogo_local"


def test_ley_desconocida_no_marca_evidencia_contra_fuente(validator):
    result = validator.validate(_claim("Segun la Ley 31.415 sobre algoritmos publicos"))
    assert result.verdict == "sin_dato"
    assert result.source_type != "verificado-contra-fuente"


# --- helpers ---------------------------------------------------------------

def test_catalogo_indexa_las_cinco_leyes():
    catalog = _infoleg_catalog_by_law()
    assert len(catalog) == len(INFOLEG_FACTS)
    assert "25326" in catalog and "27699" in catalog and "20744" in catalog


def test_variantes_no_incluyen_la_ley_correcta():
    for fact in INFOLEG_FACTS:
        variants = _infoleg_variant_laws(fact)
        from verificador.validators.official_sources import _law_number
        assert _law_number(fact["expected"]) not in variants


def test_ninguna_ley_del_catalogo_es_variante_de_otra():
    """Si una ley correcta figurara como variante erronea de otro fact,
    volveria el conflicto de veredictos contradictorios."""
    correctas = set(_infoleg_catalog_by_law())
    for fact in INFOLEG_FACTS:
        assert not (_infoleg_variant_laws(fact) & correctas), (
            f"{fact[expected][:40]} tiene como variante erronea una ley que el "
            f"catalogo considera correcta en otro registro"
        )


# --- regresion: verificado por numero de ley sin cruzar la fecha citada ----
# Encontrado el 18/08/2026 en la supervision completa de V4: un claim que
# citaba el numero de ley correcto pero una fecha de sancion equivocada
# ("Ley 25.326 sancionada en octubre de 1999", real: octubre de 2000) salia
# "verificado" porque el validador solo comprobaba la identidad numerica.
# Motivo tecnico adicional: _period_in_text() del extractor solo reconoce
# anios 20xx, asi que la fecha de una ley de los 90 ni siquiera llegaba a
# claim.period -- el validador nunca tenia la oportunidad de compararla. Se
# corrige con un parser de fecha propio de InfolegValidator, anclado a la
# palabra "sancion" para no confundir con fecha de vigencia/reglamentacion.

def test_fecha_de_sancion_incorrecta_se_refuta(validator):
    result = validator.validate(
        _claim("La Ley 25.326 de Proteccion de Datos Personales fue sancionada en octubre de 1999")
    )
    assert result.verdict == "refutado"
    assert "fecha_sancion_incorrecta" in result.diagnostic_tags


def test_fecha_de_sancion_correcta_sigue_verificando(validator):
    result = validator.validate(
        _claim("La Ley 25.326 de Proteccion de Datos Personales fue sancionada en octubre de 2000")
    )
    assert result.verdict == "verificado"


def test_fecha_de_sancion_incorrecta_anio_1900_se_detecta(validator):
    """La ley es de 1974; el extractor de periodos normal no reconoce anios
    fuera de 20xx, asi que este caso depende del parser propio del validador."""
    result = validator.validate(
        _claim("La Ley de Contrato de Trabajo (Ley 20.744) fue sancionada en septiembre de 1965")
    )
    assert result.verdict == "refutado"


def test_sin_fecha_de_sancion_explicita_no_se_afecta(validator):
    """Sin fecha de sancion afirmada, la identidad (numero de ley) sigue
    alcanzando para verificar, igual que antes de este fix."""
    result = validator.validate(
        _claim("La Ley 25.326 de Proteccion de Datos Personales es la norma argentina sobre datos personales")
    )
    assert result.verdict == "verificado"


def test_fecha_de_promulgacion_no_se_confunde_con_fecha_de_sancion(validator):
    """'sancionada en noviembre de 2022, promulgada en diciembre de 2022' no
    debe leer 'diciembre' como si fuera la fecha de sancion."""
    from verificador.validators.official_sources import _sanction_date_in_text
    text = (
        "la ley 27.699 fue sancionada en noviembre de 2022 y promulgada en "
        "diciembre de 2022"
    )
    assert _sanction_date_in_text(text) == (2022, 11)
