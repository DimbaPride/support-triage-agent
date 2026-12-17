"""Backend that shells out to the locally installed Claude Code CLI in headless mode.

Used for demos/evals on a machine that has Claude Code logged in but no API key:
    claude -p --output-format json --json-schema <schema> --tools "" --system-prompt <...>
Tools are disabled and the process runs in a scratch directory with no project settings,
no MCP servers and no slash commands, so the model only sees the prompt it is given.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
import time
from typing import Any

from .base import BackendError, LLMResponse


class ClaudeCodeBackend:
    name = "claude_code"

    def __init__(self, model: str | None = None, timeout: int = 240, binary: str | None = None) -> None:
        self.model = model or os.environ.get("CLAUDE_CODE_MODEL", "sonnet")
        self.timeout = timeout
        self.binary = binary or os.environ.get("CLAUDE_BIN") or shutil.which("claude")
        if not self.binary:
            raise BackendError("Claude Code CLI ('claude') not found on PATH. Install it or set CLAUDE_BIN.")

    def build_command(self, system: str, schema: dict[str, Any]) -> list[str]:
        return [
            self.binary,  # type: ignore[list-item]
            "-p",
            "--output-format", "json",
            "--model", self.model,
            "--system-prompt", system,
            "--json-schema", json.dumps(schema, separators=(",", ":")),
            "--tools", "",
            "--strict-mcp-config",
            "--setting-sources", "local",
            "--disable-slash-commands",
            "--no-session-persistence",
        ]

    def complete_json(self, system: str, user: str, schema: dict[str, Any]) -> LLMResponse:
        cmd = self.build_command(system, schema)
        t0 = time.perf_counter()
        try:
            proc = subprocess.run(
                cmd,
                input=user,
                capture_output=True,
                text=True,
                encoding="utf-8",
                timeout=self.timeout,
                cwd=tempfile.gettempdir(),  # scratch dir: no project CLAUDE.md or settings
            )
        except subprocess.TimeoutExpired as exc:
            raise BackendError(f"claude CLI timed out after {self.timeout}s") from exc
        latency = int((time.perf_counter() - t0) * 1000)
        if proc.returncode != 0:
            raise BackendError(f"claude CLI exited {proc.returncode}: {proc.stderr.strip()[:300]}")
        try:
            envelope = json.loads(proc.stdout)
        except json.JSONDecodeError as exc:
            raise BackendError(f"claude CLI returned non-JSON output: {proc.stdout[:200]!r}") from exc
        if envelope.get("is_error"):
            raise BackendError(f"claude CLI reported an error: {str(envelope.get('result'))[:300]}")
        data = envelope.get("structured_output")
        if not data:
            data = envelope.get("result", "")
        return LLMResponse(data, latency, self.model)
