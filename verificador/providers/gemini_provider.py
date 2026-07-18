from __future__ import annotations

import asyncio

import google.generativeai as genai

from verificador.models import ModelResponse
from .base import ModelProvider


class GeminiProvider(ModelProvider):
    name = "gemini"

    def __init__(self, api_key: str, model: str = "gemini-1.5-flash") -> None:
        genai.configure(api_key=api_key)
        self.model_name = model
        self.model = genai.GenerativeModel(model)

    async def ask(self, question: str, run_index: int) -> ModelResponse:
        prompt = (
            "Responde en espanol rioplatense, con datos concretos y fechas. "
            "Si no estas seguro, decilo explicitamente.\n\n"
            f"Pregunta: {question}"
        )
        response = await asyncio.to_thread(self.model.generate_content, prompt)
        return ModelResponse(
            self.name,
            run_index,
            response.text or "",
            {"provider_model": self.model_name},
        )
