"""Runtime settings, read from environment variables."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]


def _float(name: str, default: float) -> float:
    try:
        return float(os.environ.get(name, default))
    except ValueError:
        return default


@dataclass
class Settings:
    backend: str = field(default_factory=lambda: os.environ.get("LLM_BACKEND", "anthropic"))
    confidence_threshold: float = field(default_factory=lambda: _float("TRIAGE_CONFIDENCE_THRESHOLD", 0.6))
    auto_reply_confidence: float = field(default_factory=lambda: _float("TRIAGE_AUTO_REPLY_CONFIDENCE", 0.8))
    audit_log: Path | None = field(
        default_factory=lambda: Path(os.environ.get("AUDIT_LOG", PROJECT_ROOT / "logs" / "audit.jsonl"))
    )
    kb_dir: Path = field(
        default_factory=lambda: Path(os.environ.get("KB_DIR") or PROJECT_ROOT / "kb")
    )
    slack_webhook_url: str | None = field(default_factory=lambda: os.environ.get("SLACK_WEBHOOK_URL") or None)
    webhook_secret: str | None = field(default_factory=lambda: os.environ.get("WEBHOOK_SECRET") or None)
    top_k: int = 4
