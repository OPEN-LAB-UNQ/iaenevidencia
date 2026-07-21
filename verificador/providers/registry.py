from __future__ import annotations

from verificador.config import Settings
from .demo import DemoProvider


def build_providers(settings: Settings, names: list[str]):
    providers = []
    for name in names:
        normalized = name.strip().lower()
        if normalized == "chatgpt" and settings.openai_api_key:
            from .openai_provider import ChatGPTProvider

            providers.append(ChatGPTProvider(settings.openai_api_key))
        elif normalized == "claude" and settings.anthropic_api_key:
            from .anthropic_provider import ClaudeProvider

            providers.append(ClaudeProvider(settings.anthropic_api_key))
        elif normalized == "gemini" and settings.gemini_api_key:
            from .gemini_provider import GeminiProvider

            providers.append(GeminiProvider(settings.gemini_api_key, settings.gemini_model))
        elif normalized == "deepseek" and settings.deepseek_api_key:
            from .deepseek_provider import DeepSeekProvider

            providers.append(
                DeepSeekProvider(settings.deepseek_api_key, settings.deepseek_base_url, settings.deepseek_model)
            )
        elif normalized in {"ollama", "llama", "cerebro-llama", "cerebro_llama"} and settings.ollama_base_url:
            from .ollama_provider import OllamaProvider

            providers.append(OllamaProvider(settings.ollama_base_url, settings.ollama_api_key, settings.ollama_model))
        else:
            providers.append(DemoProvider(normalized))
    return providers
