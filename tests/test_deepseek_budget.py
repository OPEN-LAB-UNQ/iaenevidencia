from __future__ import annotations

import asyncio
from types import SimpleNamespace

from verificador.deepseek_budget import DeepSeekBudget
from verificador.providers.deepseek_provider import DeepSeekProvider


def test_deepseek_budget_blocks_when_reserve_exceeds_limit(tmp_path):
    budget = DeepSeekBudget(
        monthly_budget_usd=1.0,
        call_reserve_usd=0.25,
        input_price_per_1m_usd=1.0,
        output_price_per_1m_usd=1.0,
        usage_dir=tmp_path,
    )
    budget.record_call(input_tokens=800_000, output_tokens=0, response_id="prev")

    allowed, status = budget.can_call()

    assert allowed is False
    assert status["estimated_spend_usd"] == 0.8
    assert status["projected_spend_usd"] == 1.05


def test_deepseek_provider_returns_fallback_without_api_call(tmp_path):
    budget = DeepSeekBudget(
        monthly_budget_usd=0.01,
        call_reserve_usd=0.25,
        input_price_per_1m_usd=1.0,
        output_price_per_1m_usd=1.0,
        usage_dir=tmp_path,
    )
    provider = DeepSeekProvider("test-key", budget=budget)

    async def fail_create(**kwargs):
        raise AssertionError("DeepSeek API should not be called when budget is blocked")

    provider.client.chat.completions.create = fail_create
    response = asyncio.run(provider.ask("Pregunta de prueba", 1))

    assert response.model_name == "deepseek"
    assert response.raw["budget_blocked"] is True
    assert response.raw["fallback"] == "monthly_budget_exceeded"
    assert "fallback operativo" in response.text


def test_deepseek_provider_records_usage_after_success(tmp_path):
    budget = DeepSeekBudget(
        monthly_budget_usd=20.0,
        call_reserve_usd=0.25,
        input_price_per_1m_usd=1.0,
        output_price_per_1m_usd=2.0,
        usage_dir=tmp_path,
    )
    provider = DeepSeekProvider("test-key", budget=budget)

    async def fake_create(**kwargs):
        return SimpleNamespace(
            id="resp-1",
            choices=[SimpleNamespace(message=SimpleNamespace(content="Respuesta DeepSeek"))],
            usage=SimpleNamespace(prompt_tokens=1000, completion_tokens=500),
        )

    provider.client.chat.completions.create = fake_create
    response = asyncio.run(provider.ask("Pregunta de prueba", 1))

    assert response.text == "Respuesta DeepSeek"
    assert response.raw["budget"]["calls"] == 1
    assert response.raw["budget"]["estimated_spend_usd"] == 0.002
