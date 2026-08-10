from __future__ import annotations

import time
from abc import ABC, abstractmethod
from dataclasses import dataclass


@dataclass(frozen=True)
class LLMResult:
    provider: str
    model: str
    text: str
    latency_ms: int
    error: str | None = None
    #: Temperatura efectivamente usada. Se registra porque hasta el 09/08/2026
    #: cada proveedor corria con la suya y la comparacion entre modelos estaba
    #: contaminada por esa diferencia.
    temperature: float | None = None

    @property
    def ok(self) -> bool:
        return self.error is None


class LLMProvider(ABC):
    provider: str
    model: str

    @abstractmethod
    async def query(self, prompt: str) -> LLMResult:
        raise NotImplementedError


def elapsed_ms(start: float) -> int:
    return int((time.perf_counter() - start) * 1000)

