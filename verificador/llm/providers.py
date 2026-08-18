from __future__ import annotations

import asyncio
import logging
import os
import time
from collections.abc import Awaitable, Callable

import aiohttp
from anthropic import AsyncAnthropic
from google import genai
from google.genai.types import GenerateContentConfig, HttpOptions
from openai import AsyncOpenAI

from verificador.config import Settings
from verificador.deepseek_budget import DeepSeekBudget
from .base import LLMProvider, LLMResult, elapsed_ms

logger = logging.getLogger(__name__)

#: Temperatura de muestreo comun a los cinco proveedores. Ver CHANGELOG.
#: Se declara y se registra: es una condicion experimental, no un detalle.
SAMPLING_TEMPERATURE = float(os.getenv("VERIFICADOR_TEMPERATURE", "0.2"))

#: Tiempo maximo por intento de llamada a un modelo. Elevado de 45 a 120 el
#: 09/08/2026: con la consigna de dos bloques DeepSeek pasa a tardar unos 85s
#: y quedaba fuera de la serie por timeout, no por falla del proveedor.
LLM_TIMEOUT_SECONDS = int(os.getenv("VERIFICADOR_LLM_TIMEOUT", "180"))

# DeepSeek necesita limites propios: si usa el timeout general con reintentos
# largos puede consumir casi toda la ventana del runner y terminar igual sin
# respuesta. Mantenerlo configurable permite ajustar la V4 sin tocar codigo.
DEEPSEEK_TIMEOUT_SECONDS = int(os.getenv("DEEPSEEK_TIMEOUT_SECONDS", "150"))
DEEPSEEK_RETRIES = int(os.getenv("DEEPSEEK_RETRIES", "0"))
DEEPSEEK_MAX_TOKENS = int(os.getenv("DEEPSEEK_MAX_TOKENS", "1200"))


RetryCall = Callable[[], Awaitable[str]]


async def _with_retries(provider: str, model: str, call: RetryCall, retries: int = 2, timeout: int = LLM_TIMEOUT_SECONDS, temperature: float | None = SAMPLING_TEMPERATURE) -> LLMResult:
    start = time.perf_counter()
    last_error: Exception | None = None
    for attempt in range(retries + 1):
        try:
            text = await asyncio.wait_for(call(), timeout=timeout)
            return LLMResult(
                provider=provider,
                model=model,
                text=text,
                latency_ms=elapsed_ms(start),
                temperature=temperature,
            )
        except Exception as exc:  # SDKs expose provider-specific error classes; keep boundary stable.
            last_error = exc
            logger.warning(
                "llm.query_failed",
                extra={"provider": provider, "model": model, "attempt": attempt + 1, "timeout": timeout, "error": repr(exc)},
            )
            if attempt < retries:
                await asyncio.sleep(0.5 * (attempt + 1))
    return LLMResult(
        provider=provider,
        model=model,
        text="",
        latency_ms=elapsed_ms(start),
        error=repr(last_error) if last_error else "unknown_error",
        temperature=temperature,
    )


class OpenAIProvider(LLMProvider):
    provider = "openai"

    def __init__(self, settings: Settings, model: str = "gpt-4o-mini") -> None:
        self.model = model
        self.client = AsyncOpenAI(api_key=settings.openai_api_key)

    async def query(self, prompt: str) -> LLMResult:
        async def call() -> str:
            response = await self.client.responses.create(
                model=self.model, input=prompt, temperature=SAMPLING_TEMPERATURE
            )
            return response.output_text

        return await _with_retries(self.provider, self.model, call)


class DeepSeekProvider(LLMProvider):
    provider = "deepseek"

    def __init__(self, settings: Settings, budget: DeepSeekBudget | None = None) -> None:
        self.model = settings.deepseek_model
        self.client = AsyncOpenAI(
            api_key=settings.deepseek_api_key or "missing-deepseek-key",
            base_url=settings.deepseek_base_url,
        )
        self.budget = budget or DeepSeekBudget.from_env()

    async def query(self, prompt: str) -> LLMResult:
        allowed, budget_status = self.budget.can_call()
        if not allowed:
            self.budget.record_blocked_call("monthly_budget_exceeded")
            return LLMResult(
                provider=self.provider,
                model=self.model,
                text=(
                    "DeepSeek no fue consultado porque se alcanzo el presupuesto mensual "
                    "configurado para la API. Esta respuesta es un fallback operativo."
                ),
                latency_ms=0,
                error="monthly_budget_exceeded",
            )

        async def call() -> str:
            response = await self.client.chat.completions.create(
                model=self.model,
                messages=[{"role": "user", "content": prompt}],
                stream=False,
                temperature=SAMPLING_TEMPERATURE,
                max_tokens=DEEPSEEK_MAX_TOKENS,
                timeout=DEEPSEEK_TIMEOUT_SECONDS,
            )
            usage = getattr(response, "usage", None)
            input_tokens = int(getattr(usage, "prompt_tokens", 0) or 0)
            output_tokens = int(getattr(usage, "completion_tokens", 0) or 0)
            if input_tokens or output_tokens:
                self.budget.record_call(
                    input_tokens=input_tokens,
                    output_tokens=output_tokens,
                    response_id=getattr(response, "id", ""),
                )
            else:
                self.budget.record_unmetered_call(response_id=getattr(response, "id", ""))
            if not response.choices:
                return ""
            return response.choices[0].message.content or ""

        return await _with_retries(
            self.provider,
            self.model,
            call,
            retries=DEEPSEEK_RETRIES,
            timeout=DEEPSEEK_TIMEOUT_SECONDS,
        )


class OllamaProvider(LLMProvider):
    """Habla la API nativa de Ollama (/api/generate) del endpoint dedicado.

    El endpoint (api-iaenevidencia.entornodepruebas.com.ar) fuerza su propio
    modelo del lado del proxy via header, asi que no hace falta mandarlo; no
    es compatible con el formato de chat completions de OpenAI.
    """

    provider = "ollama"

    def __init__(self, settings: Settings) -> None:
        self.model = settings.ollama_model
        self.base_url = settings.ollama_base_url.rstrip("/")
        self.api_key = settings.ollama_api_key

    async def query(self, prompt: str) -> LLMResult:
        async def call() -> str:
            headers = {"Content-Type": "application/json"}
            if self.api_key:
                headers["Authorization"] = f"Bearer {self.api_key}"
            payload = {
                "prompt": prompt,
                "stream": False,
                "options": {
                    "temperature": SAMPLING_TEMPERATURE,
                    "top_p": 0.9,
                    "num_predict": 1200,
                },
            }
            async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=150)) as session:
                async with session.post(
                    f"{self.base_url}/api/generate", json=payload, headers=headers
                ) as response:
                    response.raise_for_status()
                    data = await response.json()
            return data.get("response") or ""

        return await _with_retries(self.provider, self.model, call, timeout=180)


class AnthropicProvider(LLMProvider):
    provider = "anthropic"

    def __init__(self, settings: Settings, model: str = "claude-haiku-4-5-20251001") -> None:
        self.model = model
        self.client = AsyncAnthropic(api_key=settings.anthropic_api_key)

    async def query(self, prompt: str) -> LLMResult:
        async def call() -> str:
            response = await self.client.messages.create(
                model=self.model,
                max_tokens=1200,
                messages=[{"role": "user", "content": prompt}],
                temperature=SAMPLING_TEMPERATURE,
            )
            return "\n".join(block.text for block in response.content if getattr(block, "type", "") == "text")

        return await _with_retries(self.provider, self.model, call)


class GeminiProvider(LLMProvider):
    provider = "gemini"

    def __init__(self, settings: Settings, model: str | None = None) -> None:
        self.model = model or settings.gemini_model
        if settings.google_cloud_project:
            os.environ["GOOGLE_CLOUD_PROJECT"] = settings.google_cloud_project
        if settings.google_cloud_location:
            os.environ["GOOGLE_CLOUD_LOCATION"] = settings.google_cloud_location
        if settings.google_genai_use_enterprise:
            os.environ["GOOGLE_GENAI_USE_ENTERPRISE"] = "True"
        if settings.google_application_credentials:
            os.environ["GOOGLE_APPLICATION_CREDENTIALS"] = settings.google_application_credentials

        if settings.google_application_credentials and settings.google_cloud_project:
            self.client = genai.Client(
                vertexai=True,
                project=settings.google_cloud_project,
                location=settings.google_cloud_location,
                http_options=HttpOptions(api_version="v1"),
            )
        elif settings.google_genai_use_enterprise:
            self.client = genai.Client(http_options=HttpOptions(api_version="v1"))
        else:
            self.client = genai.Client(api_key=settings.gemini_api_key)

    async def query(self, prompt: str) -> LLMResult:
        async def call() -> str:
            response = await asyncio.to_thread(
                self.client.models.generate_content,
                model=self.model,
                contents=prompt,
                config=GenerateContentConfig(temperature=SAMPLING_TEMPERATURE),
            )
            return response.text or ""

        return await _with_retries(self.provider, self.model, call)
