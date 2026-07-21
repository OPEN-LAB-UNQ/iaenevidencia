from __future__ import annotations

import aiohttp

from verificador.models import ModelResponse
from .base import ModelProvider


class OllamaProvider(ModelProvider):
    """Habla la API nativa de Ollama (/api/generate) del endpoint dedicado.

    El endpoint fuerza su propio modelo del lado del proxy via header, asi
    que no hace falta mandarlo; no es compatible con chat completions estilo
    OpenAI.
    """

    name = "ollama"

    def __init__(self, base_url: str, api_key: str, model: str = "llama local") -> None:
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.model = model

    async def ask(self, question: str, run_index: int) -> ModelResponse:
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        payload = {
            "prompt": (
                "Responde en espanol claro, con datos concretos y fechas. "
                "Si no estas seguro, decilo explicitamente.\n\n" + question
            ),
            "stream": False,
        }
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=150)) as session:
            async with session.post(
                f"{self.base_url}/api/generate", json=payload, headers=headers
            ) as response:
                response.raise_for_status()
                data = await response.json()
        text = data.get("response") or ""
        return ModelResponse(
            self.name,
            run_index,
            text,
            {"provider_model": self.model, "id": data.get("created_at", "")},
        )
