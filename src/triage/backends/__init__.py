from __future__ import annotations

from .base import BackendError, LLMBackend, LLMResponse


def get_backend(name: str | None = None, **kwargs) -> LLMBackend:
    """Select a backend by name, or from env LLM_BACKEND (default: anthropic)."""
    import os

    name = (name or os.environ.get("LLM_BACKEND", "anthropic")).lower()
    if name == "anthropic":
        from .anthropic_backend import AnthropicBackend

        return AnthropicBackend(**kwargs)
    if name in ("claude_code", "claude-code"):
        from .claude_code import ClaudeCodeBackend

        return ClaudeCodeBackend(**kwargs)
    raise ValueError(f"Unknown LLM_BACKEND {name!r}; use 'anthropic' or 'claude_code'")


__all__ = ["BackendError", "LLMBackend", "LLMResponse", "get_backend"]
