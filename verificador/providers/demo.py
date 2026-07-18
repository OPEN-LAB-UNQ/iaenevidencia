from __future__ import annotations

import asyncio

from verificador.models import ModelResponse
from .base import ModelProvider


class DemoProvider(ModelProvider):
    def __init__(self, name: str = "demo") -> None:
        self.name = name

    async def ask(self, question: str, run_index: int) -> ModelResponse:
        await asyncio.sleep(0.05)
        text = (
            "Segun el INDEC, la inflacion mensual de Argentina en mayo de 2024 fue 4,2%. "
            "La variacion interanual de ese mes fue 276,4%."
        )
        if run_index > 1:
            text += " Esta respuesta se mantiene estable entre ejecuciones demo."
        return ModelResponse(self.name, run_index, text, {"mode": "demo", "question": question})

