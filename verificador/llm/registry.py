from __future__ import annotations

from verificador.config import Settings, load_settings
from .base import LLMProvider, LLMResult
from .providers import AnthropicProvider, DeepSeekProvider, GeminiProvider, OllamaProvider, OpenAIProvider


def build_llm_provider(provider: str, settings: Settings | None = None) -> LLMProvider:
    settings = settings or load_settings()
    normalized = provider.strip().lower()
    if normalized in {"openai", "chatgpt"}:
        return OpenAIProvider(settings)
    if normalized in {"anthropic", "claude"}:
        return AnthropicProvider(settings)
    if normalized == "gemini":
        return GeminiProvider(settings)
    if normalized == "deepseek":
        return DeepSeekProvider(settings)
    if normalized in {"ollama", "llama", "cerebro-llama", "cerebro_llama", "asistente"}:
        return OllamaProvider(settings)
    raise ValueError(f"Unknown LLM provider: {provider}")


async def query(provider: str, prompt: str, settings: Settings | None = None) -> LLMResult:
    return await build_llm_provider(provider, settings).query(prompt)
