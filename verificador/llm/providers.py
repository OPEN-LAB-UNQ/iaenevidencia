from __future__ import annotations

import asyncio
import logging
import os
import time
from collections.abc import Awaitable, Callable

from anthropic import AsyncAnthropic
from google import genai
from google.genai.types import HttpOptions
from openai import AsyncOpenAI

from verificador.config import Settings
from .base import LLMProvider, LLMResult, elapsed_ms

logger = logging.getLogger(__name__)

RetryCall = Callable[[], Awaitable[str]]


async def _with_retries(provider: str, model: str, call: RetryCall, retries: int = 2) -> LLMResult:
    start = time.perf_counter()
    last_error: Exception | None = None
    for attempt in range(retries + 1):
        try:
            text = await asyncio.wait_for(call(), timeout=45)
            return LLMResult(provider=provider, model=model, text=text, latency_ms=elapsed_ms(start))
        except Exception as exc:  # SDKs expose provider-specific error classes; keep boundary stable.
            last_error = exc
            logger.warning(
                "llm.query_failed",
                extra={"provider": provider, "model": model, "attempt": attempt + 1, "error": repr(exc)},
            )
            if attempt < retries:
                await asyncio.sleep(0.5 * (attempt + 1))
    return LLMResult(
        provider=provider,
        model=model,
        text="",
        latency_ms=elapsed_ms(start),
        error=repr(last_error) if last_error else "unknown_error",
    )


class OpenAIProvider(LLMProvider):
    provider = "openai"

    def __init__(self, settings: Settings, model: str = "gpt-4o-mini") -> None:
        self.model = model
        self.client = AsyncOpenAI(api_key=settings.openai_api_key)

    async def query(self, prompt: str) -> LLMResult:
        async def call() -> str:
            response = await self.client.responses.create(model=self.model, input=prompt)
            return response.output_text

        return await _with_retries(self.provider, self.model, call)


class OllamaProvider(LLMProvider):
    provider = "ollama"

    def __init__(self, settings: Settings) -> None:
        self.model = settings.ollama_model
        self.client = AsyncOpenAI(
            api_key=settings.ollama_api_key or "missing-ollama-key",
            base_url=settings.ollama_base_url,
        )

    async def query(self, prompt: str) -> LLMResult:
        async def call() -> str:
            response = await self.client.chat.completions.create(
                model=self.model,
                messages=[{"role": "user", "content": prompt}],
                stream=False,
            )
            if not response.choices:
                return ""
            return response.choices[0].message.content or ""

        return await _with_retries(self.provider, self.model, call)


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
            )
            return response.text or ""

        return await _with_retries(self.provider, self.model, call)
