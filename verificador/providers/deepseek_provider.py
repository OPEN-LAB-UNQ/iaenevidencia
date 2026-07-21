from __future__ import annotations

from openai import AsyncOpenAI

from verificador.models import ModelResponse
from .base import ModelProvider


class DeepSeekProvider(ModelProvider):
    name = "deepseek"

    def __init__(
        self,
        api_key: str,
        base_url: str = "https://api.deepseek.com",
        model: str = "deepseek-chat",
    ) -> None:
        self.client = AsyncOpenAI(api_key=api_key or "missing-deepseek-key", base_url=base_url)
        self.model = model

    async def ask(self, question: str, run_index: int) -> ModelResponse:
        response = await self.client.chat.completions.create(
            model=self.model,
            messages=[
                {
                    "role": "system",
                    "content": (
                        "Responde en espanol rioplatense, con datos concretos y fechas. "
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
            {"provider_model": self.model, "id": getattr(response, "id", "")},
        )
