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


def _settings_for_llm():
    from verificador.config import Settings
    from pathlib import Path

    return Settings(
        anthropic_api_key="",
        openai_api_key="test-openai",
        gemini_api_key="",
        gemini_model="gemini-test",
        deepseek_api_key="test-deepseek",
        deepseek_base_url="https://api.deepseek.test",
        deepseek_model="deepseek-v4-flash",
        google_cloud_project="",
        google_cloud_location="global",
        google_genai_use_enterprise=False,
        google_application_credentials="",
        ollama_base_url="",
        ollama_api_key="",
        ollama_model="ollama-test",
        flask_secret_key="test-secret",
        db_path=Path("test.sqlite3"),
        report_dir=Path("reports"),
        audit_log=Path("audit.jsonl"),
    )


def test_llm_deepseek_provider_blocks_without_api_call(tmp_path):
    from verificador.llm.providers import DeepSeekProvider as LLMDeepSeekProvider

    budget = DeepSeekBudget(
        monthly_budget_usd=0.01,
        call_reserve_usd=0.25,
        input_price_per_1m_usd=1.0,
        output_price_per_1m_usd=1.0,
        usage_dir=tmp_path,
    )
    provider = LLMDeepSeekProvider(_settings_for_llm(), budget=budget)

    async def fail_create(**kwargs):
        raise AssertionError("DeepSeek API should not be called when budget is blocked")

    provider.client.chat.completions.create = fail_create
    response = asyncio.run(provider.query("Prompt de prueba"))

    assert response.provider == "deepseek"
    assert response.error == "monthly_budget_exceeded"
    assert response.ok is False
    assert "fallback operativo" in response.text


def test_llm_deepseek_provider_records_usage_after_success(tmp_path):
    from verificador.llm.providers import DeepSeekProvider as LLMDeepSeekProvider

    budget = DeepSeekBudget(
        monthly_budget_usd=20.0,
        call_reserve_usd=0.25,
        input_price_per_1m_usd=1.0,
        output_price_per_1m_usd=2.0,
        usage_dir=tmp_path,
    )
    provider = LLMDeepSeekProvider(_settings_for_llm(), budget=budget)

    async def fake_create(**kwargs):
        return SimpleNamespace(
            id="llm-resp-1",
            choices=[SimpleNamespace(message=SimpleNamespace(content="Respuesta DeepSeek web"))],
            usage=SimpleNamespace(prompt_tokens=1000, completion_tokens=500),
        )

    provider.client.chat.completions.create = fake_create
    response = asyncio.run(provider.query("Prompt de prueba"))

    assert response.text == "Respuesta DeepSeek web"
    assert response.ok is True
    usage = budget._read_usage(budget.usage_path())
    assert usage["calls"] == 1
    assert usage["estimated_spend_usd"] == 0.002


def test_llm_deepseek_provider_uses_bounded_timeout_and_tokens(tmp_path, monkeypatch):
    import verificador.llm.providers as providers_module

    budget = DeepSeekBudget(
        monthly_budget_usd=20.0,
        call_reserve_usd=0.25,
        input_price_per_1m_usd=1.0,
        output_price_per_1m_usd=2.0,
        usage_dir=tmp_path,
    )
    provider = providers_module.DeepSeekProvider(_settings_for_llm(), budget=budget)
    captured = {}

    async def fake_create(**kwargs):
        captured["create_kwargs"] = kwargs
        return SimpleNamespace(
            id="llm-limits",
            choices=[SimpleNamespace(message=SimpleNamespace(content="Respuesta DeepSeek acotada"))],
            usage=SimpleNamespace(prompt_tokens=1000, completion_tokens=500),
        )

    async def fake_with_retries(provider_name, model, call, retries=2, timeout=providers_module.LLM_TIMEOUT_SECONDS, temperature=None):
        captured["retry_kwargs"] = {
            "provider": provider_name,
            "model": model,
            "retries": retries,
            "timeout": timeout,
            "temperature": temperature,
        }
        text = await call()
        return providers_module.LLMResult(
            provider=provider_name,
            model=model,
            text=text,
            latency_ms=1,
            temperature=temperature,
        )

    provider.client.chat.completions.create = fake_create
    monkeypatch.setattr(providers_module, "_with_retries", fake_with_retries)

    response = asyncio.run(provider.query("Prompt de prueba"))

    assert response.text == "Respuesta DeepSeek acotada"
    assert captured["create_kwargs"]["max_tokens"] == providers_module.DEEPSEEK_MAX_TOKENS
    assert captured["create_kwargs"]["timeout"] == providers_module.DEEPSEEK_TIMEOUT_SECONDS
    assert captured["retry_kwargs"]["retries"] == providers_module.DEEPSEEK_RETRIES
    assert captured["retry_kwargs"]["timeout"] == providers_module.DEEPSEEK_TIMEOUT_SECONDS
