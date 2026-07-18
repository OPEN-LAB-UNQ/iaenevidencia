from __future__ import annotations

from anthropic import AsyncAnthropic

from verificador.models import ModelResponse
from .base import ModelProvider


class ClaudeProvider(ModelProvider):
    name = "claude"

    def __init__(self, api_key: str, model: str = "claude-3-5-haiku-latest") -> None:
        self.client = AsyncAnthropic(api_key=api_key)
        self.model = model

    async def ask(self, question: str, run_index: int) -> ModelResponse:
        response = await self.client.messages.create(
            model=self.model,
            max_tokens=900,
            system="Responde en espanol rioplatense, con datos concretos y fechas. Si no estas seguro, decilo.",
            messages=[{"role": "user", "content": question}],
        )
        text = "\n".join(block.text for block in response.content if getattr(block, "type", "") == "text")
        return ModelResponse(self.name, run_index, text, {"provider_model": self.model, "id": response.id})
