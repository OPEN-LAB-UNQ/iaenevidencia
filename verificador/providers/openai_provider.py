from __future__ import annotations

from openai import AsyncOpenAI

from verificador.models import ModelResponse
from .base import ModelProvider


class ChatGPTProvider(ModelProvider):
    name = "chatgpt"

    def __init__(self, api_key: str, model: str = "gpt-4o-mini") -> None:
        self.client = AsyncOpenAI(api_key=api_key)
        self.model = model

    async def ask(self, question: str, run_index: int) -> ModelResponse:
        response = await self.client.responses.create(
            model=self.model,
            input=[
                {
                    "role": "system",
                    "content": (
                        "Responde en espanol rioplatense, con datos concretos y fechas. "
                        "Si no estas seguro, decilo explicitamente."
                    ),
                },
                {"role": "user", "content": question},
            ],
        )
        return ModelResponse(
            self.name,
            run_index,
            response.output_text,
            {"provider_model": self.model, "id": response.id},
        )

