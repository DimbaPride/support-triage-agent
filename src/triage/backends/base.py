from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol


class BackendError(RuntimeError):
    """The LLM backend failed (process error, API error, timeout)."""


@dataclass
class LLMResponse:
    data: dict[str, Any] | str  # parsed object if the backend returned structured output, else raw text
    latency_ms: int
    model: str


class LLMBackend(Protocol):
    name: str
    model: str

    def complete_json(self, system: str, user: str, schema: dict[str, Any]) -> LLMResponse: ...
