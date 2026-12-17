"""Backend for clients who bring their own Anthropic API key. Uses forced tool use for structured output."""
from __future__ import annotations

import os
import time
from typing import Any

from .base import BackendError, LLMResponse

TOOL_NAME = "submit_triage"


class AnthropicBackend:
    name = "anthropic"

    def __init__(self, model: str | None = None, client: Any = None, max_tokens: int = 2048) -> None:
        self.model = model or os.environ.get("ANTHROPIC_MODEL", "claude-sonnet-5-5")
        self.max_tokens = max_tokens
        if client is None:
            import anthropic  # reads ANTHROPIC_API_KEY from the environment

            client = anthropic.Anthropic(timeout=60.0, max_retries=2)
        self._client = client

    def complete_json(self, system: str, user: str, schema: dict[str, Any]) -> LLMResponse:
        t0 = time.perf_counter()
        try:
            msg = self._client.messages.create(
                model=self.model,
                max_tokens=self.max_tokens,
                system=system,
                messages=[{"role": "user", "content": user}],
                tools=[
                    {
                        "name": TOOL_NAME,
                        "description": "Submit the structured triage result for this ticket.",
                        "input_schema": schema,
                    }
                ],
                tool_choice={"type": "tool", "name": TOOL_NAME},
            )
        except Exception as exc:  # SDK raises several error types; surface one
            raise BackendError(f"Anthropic API call failed: {type(exc).__name__}: {exc}") from exc
        for block in msg.content:
            if getattr(block, "type", None) == "tool_use" and block.name == TOOL_NAME:
                return LLMResponse(dict(block.input), int((time.perf_counter() - t0) * 1000), self.model)
        text = "".join(getattr(b, "text", "") for b in msg.content)
        return LLMResponse(text, int((time.perf_counter() - t0) * 1000), self.model)
