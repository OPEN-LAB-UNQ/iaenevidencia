from __future__ import annotations

from abc import ABC, abstractmethod

from verificador.models import ModelResponse


class ModelProvider(ABC):
    name: str

    @abstractmethod
    async def ask(self, question: str, run_index: int) -> ModelResponse:
        raise NotImplementedError

