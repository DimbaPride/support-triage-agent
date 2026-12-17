"""Slack incoming-webhook escalation. Dry-run unless SLACK_WEBHOOK_URL is set."""
from __future__ import annotations

import json
from typing import Any, Callable

import httpx

from .models import Ticket, TriageResult

_EMOJI = {"P1": ":rotating_light:", "P2": ":warning:", "P3": ":large_blue_circle:", "P4": ":white_circle:"}


def _clip(s: str, n: int) -> str:
    s = " ".join(s.split())
    return s if len(s) <= n else s[: n - 1] + "…"


def build_payload(result: TriageResult, ticket: Ticket, redacted_subject: str) -> dict[str, Any]:
    """Slack Block Kit message. Uses the redacted subject; the customer's body is never posted."""
    p = result.priority.value
    fields = [
        ("Priority", f"{_EMOJI[p]} {p}"),
        ("Category", result.category.value),
        ("Tier", ticket.customer_tier.value),
        ("Sentiment", result.sentiment.value),
        ("Effort (1-5)", str(result.effort_score)),
        ("Confidence", f"{result.confidence:.2f}"),
    ]
    blocks: list[dict[str, Any]] = [
        {"type": "header", "text": {"type": "plain_text", "text": _clip(f"Escalation: ticket {result.ticket_id}", 150)}},
        {"type": "section", "text": {"type": "mrkdwn", "text": f"*{_clip(redacted_subject or '(no subject)', 200)}*\n{_clip(result.summary, 400)}"}},
        {"type": "section", "fields": [{"type": "mrkdwn", "text": f"*{k}*\n{v}"} for k, v in fields]},
        {"type": "section", "text": {"type": "mrkdwn", "text": "*Why escalated*\n" + "\n".join(f"• {r}" for r in result.routing_reasons)}},
        {"type": "section", "text": {"type": "mrkdwn", "text": f"*Draft reply (not sent - needs human review)*\n>{_clip(result.reply_draft, 500)}"}},
        {"type": "context", "elements": [{"type": "mrkdwn", "text": f"Queue: {result.queue} | KB: {', '.join(result.cited_chunks) or 'none'} | draft only, nothing was sent to the customer"}]},
    ]
    return {"text": f"[{p}] {result.category.value} escalation for ticket {result.ticket_id}: {_clip(result.summary, 140)}", "blocks": blocks}


class SlackNotifier:
    def __init__(self, webhook_url: str | None = None, out: Callable[[str], None] = print, client: httpx.Client | None = None) -> None:
        self.webhook_url = webhook_url
        self.out = out
        self._client = client

    @property
    def dry_run(self) -> bool:
        return not self.webhook_url

    def send(self, payload: dict[str, Any]) -> str:
        """Returns 'dry_run', 'sent' or 'error: ...'. Never raises (escalation must not break triage)."""
        if self.dry_run:
            self.out("[slack dry-run] POST <SLACK_WEBHOOK_URL>\n" + json.dumps(payload, indent=2, ensure_ascii=False))
            return "dry_run"
        try:
            client = self._client or httpx.Client(timeout=10)
            r = client.post(self.webhook_url, json=payload)  # type: ignore[arg-type]
            r.raise_for_status()
            return "sent"
        except Exception as exc:
            return f"error: {type(exc).__name__}"
