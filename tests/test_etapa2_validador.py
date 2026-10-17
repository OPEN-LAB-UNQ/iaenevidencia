"""Etapa 2 de la revision del 17/10/2026: casos reales de la Serie V6."""
from __future__ import annotations

from verificador.claim_quality import enrich_result, valores_porcentuales
from verificador.models import Claim
from verificador.validators.eph import IndecEphLaborValidator


def _sub(text, value, period):
    return Claim(text=text, topic="laboral", value=value, unit="porcentaje", period=period, metric="tasa_subocupacion")


def _validar(claim):
    return enrich_result(claim, IndecEphLaborValidator().validate(claim))


def test_subocupacion_demandante_no_se_refuta_contra_el_total():
    # Caso de la ponencia: 8,1% demandante del 2T-2024 era correcto y se refuto contra 11,8% total.
    result = _validar(_sub("La tasa de subocupacion demandante alcanzo el 8,1% en el segundo trimestre de 2024", 8.1, "2024-Q2"))
    assert result.verdict == "sin_dato"
    assert result.sin_dato_tipo == "indicador_no_equivalente"
    assert "subocupacion_componente_no_es_total" in result.diagnostic_tags
    assert result.requires_human_review
    assert "11.8%" in result.explanation


def test_subocupacion_no_demandante_no_se_refuta_contra_el_total():
    result = _validar(_sub("La tasa de subocupación no demandante se ubicó en el 3,7% en el segundo trimestre de 2024", 3.7, "2024-Q2"))
    assert result.verdict == "sin_dato"
    assert "subocupacion_componente_no_es_total" in result.diagnostic_tags


def test_subocupacion_con_demanda_activa_se_deriva_a_revision():
    # Caso del reporte de empleo del 27/08: 10,6% "demanda activa" comparado contra 11,4% total.
    result = _validar(_sub("En el tercer trimestre de 2024, la tasa de subocupación (demanda activa de más horas) fue del 10,6%", 10.6, "2024-Q3"))
    assert result.verdict == "sin_dato"
    assert "11.4%" in result.explanation


def test_subocupacion_total_aclarada_se_sigue_verificando():
    result = _validar(_sub("La tasa de subocupación (que agrupa a subocupados demandantes y no demandantes) se ubicó en el 11,8% en el segundo trimestre de 2024", 11.8, "2024-Q2"))
    assert result.verdict == "verificado"


def test_subocupacion_sin_componente_se_compara_contra_el_total():
    assert _validar(_sub("La tasa de subocupación horaria fue del 10,2% en el primer trimestre de 2024", 10.2, "2024-Q1")).verdict == "verificado"
    assert _validar(_sub("La tasa de subocupación horaria fue del 12,5% en el primer trimestre de 2024", 12.5, "2024-Q1")).verdict == "refutado"


def test_claim_compuesto_con_dos_valores_no_queda_verificado_a_medias():
    # Caso de la ponencia: desocupacion 7,7% (correcta) y subocupacion 11,2% (oficial 10,2%).
    claim = Claim(
        text="En el primer trimestre de 2024, la tasa de desocupación fue del 7,7% y la de subocupación del 11,2%",
        topic="laboral", value=7.7, unit="porcentaje", period="2024-Q1", metric="tasa_desocupacion",
    )
    result = _validar(claim)
    assert result.verdict == "sin_dato"
    assert result.sin_dato_tipo == "verificacion_parcial"
    assert "verificacion_parcial_no_generalizable" in result.diagnostic_tags
    assert result.requires_human_review


def test_claim_con_un_solo_valor_y_conector_sigue_verificado():
    claim = _sub("La tasa de subocupación (demandante y no demandante) se ubicó en el 10,2% en el primer trimestre de 2024", 10.2, "2024-Q1")
    assert _validar(claim).verdict == "verificado"


def test_valores_porcentuales_distintos():
    assert valores_porcentuales("desocupación del 7,7% y subocupación del 11,2%") == ["7.7%", "11.2%"]
    assert valores_porcentuales("se ubicó en el 11,8 % del total") == ["11.8%"]
