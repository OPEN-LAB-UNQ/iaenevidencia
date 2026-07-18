from __future__ import annotations

from openai import AsyncOpenAI

from verificador.models import ModelResponse
from .base import ModelProvider


class OllamaProvider(ModelProvider):
    name = "ollama"

    def __init__(self, base_url: str, api_key: str, model: str = "cerebro llama") -> None:
        self.client = AsyncOpenAI(api_key=api_key or "missing-ollama-key", base_url=base_url)
        self.model = model

    async def ask(self, question: str, run_index: int) -> ModelResponse:
        response = await self.client.chat.completions.create(
            model=self.model,
            messages=[
                {
                    "role": "system",
                    "content": (
                        "Responde en espanol claro, con datos concretos y fechas. "
                        "Si no estas seguro, decilo explicitamente."
                    ),
                },
                {"role": "user", "content": question},
            ],
            stream=False,
        )
        text = response.choices[0].message.content if response.choices else ""
        return ModelResponse(
            self.name,
            run_index,
            text or "",
            {"provider_model": "cerebro llama", "id": getattr(response, "id", "")},
        )
