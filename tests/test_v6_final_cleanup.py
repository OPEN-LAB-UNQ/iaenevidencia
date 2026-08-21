from verificador.models import Claim
from verificador.validators.registry import OfficialSourceValidator


def test_norma_por_keyword_con_contenido_no_verifica_por_tema():
    claim = Claim(
        text="La AAIP aprobo en junio de 2023 las Recomendaciones para una Inteligencia Artificial Fiable mediante la Ley de Proteccion de Datos Personales.",
        topic="ley",
        metric="norma",
    )
    result = OfficialSourceValidator().validate(claim)
    assert result.verdict == "sin_dato"
    assert result.sin_dato_tipo == "fuente_no_demuestra_claim"
    assert "fuente_no_demuestra_claim" in result.diagnostic_tags
    assert result.requires_human_review is True


def test_identidad_normativa_por_keyword_sigue_verificando_sin_contenido_extra():
    claim = Claim(
        text="La proteccion de datos personales en Argentina se vincula con la Ley 25.326.",
        topic="ley",
        metric="norma",
    )
    result = OfficialSourceValidator().validate(claim)
    assert result.verdict == "verificado"
    assert "identidad_normativa_verificada" in result.diagnostic_tags
