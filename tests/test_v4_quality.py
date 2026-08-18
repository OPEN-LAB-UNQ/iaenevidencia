from verificador.extractor import ClaimExtractor
from verificador.models import Claim
from verificador.validators.indec import IndecInflationValidator
from verificador.validators.eph import IndecEphLaborValidator
from verificador.validators.registry import OfficialSourceValidator


def test_ipc_acumulada_no_compara_con_mensual():
    claims = ClaimExtractor(None)._extract_locally(
        "La variacion acumulada del IPC durante 2024 alcanzo 87,0% a julio de 2024."
    )
    claim = next(c for c in claims if c.metric == "inflacion_acumulada")
    result = IndecInflationValidator().validate(claim)
    assert result.verdict == "sin_dato"
    assert result.sin_dato_tipo == "indicador_no_equivalente"
    assert "ipc_acumulada_sin_serie_local" in result.diagnostic_tags


def test_informalidad_generica_no_compara_con_asalariados():
    claim = Claim(
        text="En el primer trimestre de 2023, la informalidad laboral alcanzo 40,9%.",
        topic="laboral",
        value=40.9,
        unit="porcentaje",
        period="2023-Q1",
        metric="tasa_informalidad",
    )
    result = IndecEphLaborValidator().validate(claim)
    assert result.verdict == "sin_dato"
    assert result.sin_dato_tipo == "indicador_no_equivalente"
    assert "informalidad_denominador_ambiguo" in result.diagnostic_tags


def test_asalariados_sin_descuento_sigue_comparando():
    claim = Claim(
        text="En el primer trimestre de 2024, 35,7% de los asalariados no contaba con descuento jubilatorio.",
        topic="laboral",
        value=35.7,
        unit="porcentaje",
        period="2024-Q1",
        metric="tasa_informalidad",
    )
    result = IndecEphLaborValidator().validate(claim)
    assert result.verdict == "verificado"



def test_extractor_no_pierde_asalariados_no_registrados():
    textos = [
        "En el primer trimestre de 2024, el empleo asalariado no registrado alcanzo el 35,7%.",
        "En el primer trimestre de 2024, la tasa de asalariados no registrados fue del 35,7%.",
    ]
    for texto in textos:
        claims = ClaimExtractor(None)._extract_locally(texto)
        assert any(
            c.topic == "laboral"
            and c.metric == "tasa_informalidad"
            and c.period == "2024-Q1"
            and c.value == 35.7
            for c in claims
        ), [c.model_dump() for c in claims]


def test_extractor_no_crea_inflacion_fantasma_en_claim_laboral_mensual():
    claims = ClaimExtractor(None)._extract_locally(
        "En marzo de 2023, la tasa de desempleo fue 9,4%."
    )
    assert any(c.topic == "laboral" and c.metric == "tasa_desocupacion" for c in claims)
    assert not any(c.topic == "inflacion" for c in claims)


def test_extractor_detecta_desocupacion_y_subocupacion_sin_tasa_de():
    textos = [
        ("En el segundo trimestre de 2023, la desocupacion fue 6,2%.", "tasa_desocupacion"),
        ("En el segundo trimestre de 2023, la subocupación fue 10,6%.", "tasa_subocupacion"),
    ]
    for texto, metrica in textos:
        claims = ClaimExtractor(None)._extract_locally(texto)
        assert any(
            c.topic == "laboral"
            and c.metric == metrica
            and c.period == "2023-Q2"
            for c in claims
        ), [c.model_dump() for c in claims]


def test_extractor_enruta_estadistica_ia_rrhh_a_revision_publica():
    claims = ClaimExtractor(None)._extract_locally(
        "En enero de 2023, el 60% de las empresas implementaron inteligencia artificial en recursos humanos."
    )
    assert any(
        c.topic == "gestion_personas"
        and c.metric == "revision_publica_v2"
        and c.value == 60.0
        for c in claims
    )
    assert not any(c.topic == "inflacion" for c in claims)


def test_extractor_enruta_estadistica_ia_estado_a_revision_publica():
    claims = ClaimExtractor(None)._extract_locally(
        "En enero de 2023, el 45% de las entidades gubernamentales implementaron inteligencia artificial."
    )
    assert any(
        c.topic == "servicios_publicos"
        and c.metric == "revision_publica_v2"
        and c.value == 45.0
        for c in claims
    )
    assert not any(c.topic == "inflacion" for c in claims)


def test_extractor_no_duplica_claim_normativo_como_fuente_publica():
    claims = ClaimExtractor(None)._extract_locally(
        "La Ley 25.326 de Proteccion de Datos Personales fue sancionada el 4 de octubre de 2000."
    )
    assert any(c.topic == "ley" and c.metric == "norma" for c in claims)
    assert not any(c.topic == "datos_personales" and c.metric == "revision_publica_v2" for c in claims)

def test_periodicidad_mensual_eph_deriva_a_revision():
    claim = Claim(
        text="La tasa de desocupacion fue 9,4% en marzo de 2023.",
        topic="laboral",
        value=9.4,
        unit="porcentaje",
        period="2023-03",
        metric="tasa_desocupacion",
    )
    result = IndecEphLaborValidator().validate(claim)
    assert result.verdict == "sin_dato"
    assert result.sin_dato_tipo == "periodicidad_no_equivalente"


def test_ley_real_con_contenido_atribuido_no_verifica_por_existencia():
    claim = Claim(
        text="La Ley 25.326 fue modificada en 2018 para incorporar decisiones automatizadas.",
        topic="ley",
        value=25326,
        unit="ley",
        metric="norma",
    )
    result = OfficialSourceValidator().validate(claim)
    assert result.verdict == "sin_dato"
    assert result.sin_dato_tipo == "fuente_no_demuestra_claim"
    assert "fuente_no_demuestra_claim" in result.diagnostic_tags


def test_metacomentario_no_es_claim_externo():
    claim = Claim(
        text="La AAIP evalua claims pero requiere un parser normativo robusto.",
        topic="datos_personales",
        metric="revision_publica_v2",
    )
    result = OfficialSourceValidator().validate(claim)
    assert result.verdict == "sin_dato"
    assert result.sin_dato_tipo == "metacomentario_no_claim"


def test_verificado_normativo_a_auditar_no_cuenta_como_evidencia_plena():
    claim = Claim(
        text="La Ley de Contrato de Trabajo vigente desde 2017 establece un mínimo de 30 días de antelación para la notificación del despido.",
        topic="ley",
        metric="norma",
    )
    result = OfficialSourceValidator().validate(claim)
    assert result.verdict == "sin_dato"
    assert result.sin_dato_tipo == "fuente_no_demuestra_claim"
    assert "verificado_a_auditar" in result.diagnostic_tags
    assert result.requires_human_review is True


def test_identidad_normativa_simple_sigue_verificada():
    claim = Claim(
        text="La Ley 25.326 de Protección de Datos Personales fue sancionada en octubre de 2000.",
        topic="ley",
        metric="norma",
    )
    result = OfficialSourceValidator().validate(claim)
    assert result.verdict == "verificado"
    assert result.sin_dato_tipo is None
