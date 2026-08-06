from __future__ import annotations

from openai import AsyncOpenAI

from verificador.deepseek_budget import DeepSeekBudget
from verificador.models import ModelResponse
from .base import ModelProvider


class DeepSeekProvider(ModelProvider):
    name = "deepseek"

    def __init__(
        self,
        api_key: str,
        base_url: str = "https://api.deepseek.com",
        model: str = "deepseek-chat",
        budget: DeepSeekBudget | None = None,
    ) -> None:
        self.client = AsyncOpenAI(api_key=api_key or "missing-deepseek-key", base_url=base_url)
        self.model = model
        self.budget = budget or DeepSeekBudget.from_env()

    async def ask(self, question: str, run_index: int) -> ModelResponse:
        allowed, budget_status = self.budget.can_call()
        if not allowed:
            self.budget.record_blocked_call("monthly_budget_exceeded")
            return ModelResponse(
                self.name,
                run_index,
                (
                    "DeepSeek no fue consultado porque se alcanzo el presupuesto mensual "
                    "configurado para la API. Esta respuesta es un fallback operativo y "
                    "debe tratarse como sin dato para la medicion."
                ),
                {
                    "provider_model": self.model,
                    "budget_blocked": True,
                    "fallback": "monthly_budget_exceeded",
                    **budget_status,
                },
            )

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
        usage = getattr(response, "usage", None)
        input_tokens = int(getattr(usage, "prompt_tokens", 0) or 0)
        output_tokens = int(getattr(usage, "completion_tokens", 0) or 0)
        if input_tokens or output_tokens:
            budget_status = self.budget.record_call(
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                response_id=getattr(response, "id", ""),
            )
        else:
            budget_status = self.budget.record_unmetered_call(response_id=getattr(response, "id", ""))
        return ModelResponse(
            self.name,
            run_index,
            text or "",
            {
                "provider_model": self.model,
                "id": getattr(response, "id", ""),
                "budget": budget_status,
            },
        )
