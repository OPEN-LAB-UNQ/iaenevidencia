from __future__ import annotations

import pytest
from verificador.models import Claim
from verificador.validators.indec import IndecInflationValidator


def _claim(period, value, metric="inflacion_mensual"):
    return Claim(text="test", topic="inflacion", value=value, unit="porcentaje", period=period, metric=metric)


def test_verificado():
    result = IndecInflationValidator().validate(_claim("2024-05", 4.2))
    assert result.verdict == "verificado"
    assert result.confidence == 0.95


def test_refutado():
    result = IndecInflationValidator().validate(_claim("2024-05", 9.0))
    assert result.verdict == "refutado"
    assert result.confidence == 0.9


def test_sin_dato_periodo_desconocido():
    # 2016-06 es anterior al inicio computable de la serie (el indice base es
    # dic-2016, la primera variacion mensual posible es 2017-01).
    result = IndecInflationValidator().validate(_claim("2016-06", 4.2))
    assert result.verdict == "sin_dato"
    assert result.confidence == 0.0


def test_sin_dato_valor_nulo():
    claim = Claim(text="test", topic="inflacion", period="2024-05")
    result = IndecInflationValidator().validate(claim)
    assert result.verdict == "sin_dato"


def test_sin_dato_periodo_futuro():
    result = IndecInflationValidator().validate(_claim("2099-01", 2.0))
    assert result.verdict == "sin_dato"
    assert "posterior" in result.explanation.lower() or "actualiz" in result.explanation.lower()


def test_can_validate_con_periodo():
    assert IndecInflationValidator().can_validate(_claim("2024-05", 4.2)) is True


def test_can_validate_sin_periodo():
    assert IndecInflationValidator().can_validate(Claim(text="test", topic="inflacion")) is False


def test_can_validate_otro_topico():
    assert IndecInflationValidator().can_validate(Claim(text="test", topic="otro", period="2024-05")) is False


def test_tolerancia_custom_dentro():
    result = IndecInflationValidator(tolerance=0.5).validate(_claim("2024-05", 4.5))
    assert result.verdict == "verificado"


def test_tolerancia_custom_fuera():
    result = IndecInflationValidator(tolerance=0.1).validate(_claim("2024-05", 4.5))
    assert result.verdict == "refutado"


def test_interanual_verificado():
    result = IndecInflationValidator().validate(_claim("2024-05", 276.4, "inflacion_interanual"))
    assert result.verdict == "verificado"


def test_interanual_refutado():
    result = IndecInflationValidator().validate(_claim("2024-05", 100.0, "inflacion_interanual"))
    assert result.verdict == "refutado"


def test_extractor_no_confunde_mensual_con_interanual_en_claim_compuesto():
    # Regresion del bug detectado en revision humana 2026-08-18: una ventana
    # simetrica de +-80 caracteres alrededor de cada valor hacia que
    # "interanual" (que describe al segundo numero) tambien se le asignara
    # al primero, y viceversa. Ejemplo real: "En enero de 2024 la inflacion
    # mensual fue de 20,6% y la interanual alcanzo 254,2%." se etiquetaba con
    # los valores cruzados y terminaba refutado pese a ser correcto segun
    # INDEC (mensual 20,6%, interanual 254,2%).
    claims = ClaimExtractor(None)._extract_locally(
        "En enero de 2024 la inflacion mensual fue de 20,6% y la interanual "
        "alcanzo 254,2%."
    )
    by_metric = {c.metric: c.value for c in claims}
    assert by_metric["inflacion_mensual"] == 20.6
    assert by_metric["inflacion_interanual"] == 254.2


def test_extractor_interanual_pospuesto_valor_unico():
    claims = ClaimExtractor(None)._extract_locally(
        "La inflacion interanual de mayo de 2025 fue de 43,5%."
    )
    assert len(claims) == 1
    assert claims[0].metric == "inflacion_interanual"
    assert claims[0].value == 43.5


def test_extractor_no_duplica_claim_ley_y_decreto_en_la_misma_oracion():
    # Regresion del bug encontrado en revision humana manual 2026-08-18: una
    # oracion que menciona una Ley y tambien un Decreto/Resolucion (patron
    # muy comun: "Ley X ... conforme al Decreto Y") disparaba is_law_claim
    # e is_boletin_claim a la vez, y el codigo generaba dos claims con texto
    # identico bajo topics distintos ("ley" y "boletin"). Encontrado dos
    # veces: Ley 20.744 y Ley 25.326/Decreto 746/2017.
    claims = ClaimExtractor(None)._extract_locally(
        "- La Agencia de Acceso a la Informacion Publica (AAIP) es la "
        "autoridad de aplicacion de la Ley 25.326 desde 2017, conforme al "
        "Decreto 746/2017."
    )
    assert len(claims) == 1
    assert claims[0].topic == "ley"


def test_extractor_boletin_sin_mencion_de_ley_sigue_funcionando():
    claims = ClaimExtractor(None)._extract_locally(
        "- El Decreto 70/2023 fue publicado en el Boletin Oficial el 21 de "
        "diciembre de 2023."
    )
    assert len(claims) == 1
    assert claims[0].topic == "boletin"


def test_verificado_exacto_lleva_tag_de_coincidencia_exacta():
    result = IndecInflationValidator().validate(_claim("2024-05", 4.2))
    assert result.verdict == "verificado"
    assert "coincidencia_exacta" in result.diagnostic_tags
    assert "coincidencia_dentro_tolerancia" not in result.diagnostic_tags


def test_verificado_aproximado_lleva_tag_de_coincidencia_dentro_tolerancia():
    # INDEC para 2024-05 es 4.2; 4.3 esta dentro de la tolerancia por defecto
    # (0.15) pero no coincide exacto.
    result = IndecInflationValidator().validate(_claim("2024-05", 4.3))
    assert result.verdict == "verificado"
    assert "coincidencia_dentro_tolerancia" in result.diagnostic_tags
    assert "coincidencia_exacta" not in result.diagnostic_tags


def test_public_source_topic_no_confunde_iva_con_activa():
    # Regresion del bug encontrado en revision humana manual 2026-08-18: el
    # keyword tributario "iva" (Impuesto al Valor Agregado) matcheaba por
    # substring plano dentro de "activa" ("poblacion economicamente
    # activa"), enrutando un claim de desocupacion/EPH hacia ARCA/AFIP.
    ex = ClaimExtractor(None)
    fragmento = (
        "el valor publicado para el segundo trimestre de 2024 fue de 7,6% "
        "de la poblacion economicamente activa."
    )
    assert ex._public_source_topic(fragmento.lower()) is None


def test_extractor_no_confunde_desocupacion_con_informalidad_en_claim_compuesto():
    # Bug encontrado en la primera corrida real de V5 (2026-08-18): igual que
    # el cruce mensual/interanual de inflacion, _labor_metric_for_window()
    # calculaba una sola metrica para toda la oracion y se la aplicaba a
    # todos los valores encontrados. En "...desocupacion de 6,9% y empleo no
    # registrado de 31,4%..." ambos valores salian con metric=tasa_informalidad
    # porque "informalidad" tiene prioridad de busqueda y aparece en la misma
    # oracion, aunque solo describe al segundo valor.
    claims = ClaimExtractor(None)._extract_locally(
        "el ultimo dato disponible corresponde al tercer trimestre de 2024, "
        "con una tasa de desocupacion de 6,9% y empleo no registrado de "
        "31,4% del total de asalariados"
    )
    by_metric = {c.metric: c.value for c in claims}
    assert by_metric["tasa_desocupacion"] == 6.9
    assert by_metric["tasa_informalidad"] == 31.4


def test_public_source_topic_iva_como_palabra_sigue_funcionando():
    ex = ClaimExtractor(None)
    assert ex._public_source_topic("el iva se aplica sobre el consumo") == "tributario"

from verificador.extractor import ClaimExtractor
from verificador.validators.eph import IndecEphLaborValidator


def _labor_claim(period, value, metric="tasa_desocupacion"):
    return Claim(
        text="La tasa de desocupacion fue de 7,8% en el primer trimestre de 2026.",
        topic="laboral",
        value=value,
        unit="porcentaje",
        period=period,
        metric=metric,
    )


def test_eph_desocupacion_verificada():
    result = IndecEphLaborValidator().validate(_labor_claim("2026-Q1", 7.8))
    assert result.verdict == "verificado"
    assert result.expected_value == 7.8


def test_eph_desocupacion_refutada():
    result = IndecEphLaborValidator().validate(_labor_claim("2026-Q1", 10.0))
    assert result.verdict == "refutado"
    assert result.expected_value == 7.8


def test_eph_periodo_fuera_de_serie():
    """El periodo se deriva de la serie, no se fija a mano.

    Antes usaba 2025-Q4, cierto mientras la tabla tenia un unico trimestre.
    Al cargar la serie historica ese periodo paso a existir y el test fallo:
    una fecha fija codificaba un supuesto sobre la cobertura de los datos.
    """
    from verificador.data_sources import EPH_LABOR_MARKET

    cargados = EPH_LABOR_MARKET["tasa_desocupacion"]
    anio_previo = int(min(cargados).split("-Q")[0]) - 1
    fuera_de_serie = f"{anio_previo}-Q1"
    assert fuera_de_serie not in cargados

    result = IndecEphLaborValidator().validate(_labor_claim(fuera_de_serie, 7.0))
    assert result.verdict == "sin_dato"
    assert result.requires_human_review is True


def test_extractor_detecta_claim_laboral_trimestral():
    claims = ClaimExtractor(None)._extract_locally(
        "En el primer trimestre de 2026, la tasa de empleo fue de 44,8%."
    )
    assert any(
        claim.topic == "laboral"
        and claim.metric == "tasa_empleo"
        and claim.period == "2026-Q1"
        and claim.value == 44.8
        for claim in claims
    )



def test_extractor_empleo_registrado_no_es_tasa_empleo():
    claims = ClaimExtractor(None)._extract_locally(
        "En el segundo trimestre de 2023, la tasa de empleo registrado fue de 36,1%."
    )
    assert any(
        claim.topic == "laboral"
        and claim.metric == "empleo_registrado"
        and claim.period == "2023-Q2"
        and claim.value == 36.1
        for claim in claims
    )
    assert not any(claim.metric == "tasa_empleo" for claim in claims)


def test_eph_empleo_registrado_es_indicador_no_equivalente():
    claim = Claim(
        text="La tasa de empleo registrado fue de 36,1% en el segundo trimestre de 2023.",
        topic="laboral",
        value=36.1,
        unit="porcentaje",
        period="2023-Q2",
        metric="empleo_registrado",
    )
    validator = IndecEphLaborValidator()
    assert validator.can_validate(claim) is True
    result = validator.validate(claim)
    assert result.verdict == "sin_dato"
    assert result.sin_dato_tipo == "indicador_no_equivalente"
    assert result.expected_value is None
    assert result.requires_human_review is True
    assert "no son indicadores equivalentes" in result.explanation.lower()
