"""The triage pipeline: redact -> retrieve -> LLM (validated, one retry) -> deterministic routing -> audit/Slack."""
from __future__ import annotations

import json
import re
import time
from typing import Any

from pydantic import ValidationError

from .audit import AuditLog
from .backends import BackendError, LLMBackend
from .config import Settings
from .kb import KnowledgeBase, load_core
from .models import Action, LLMTriage, RetrievedChunk, Ticket, TriageResult, llm_json_schema
from .pii import Redactor
from .prompts import RETRY_SUFFIX, build_system, build_user
from .routing import decide
from .slack import SlackNotifier, build_payload


class TriageError(RuntimeError):
    """The LLM could not produce a valid result (even after one retry) or the backend failed."""

    def __init__(self, message: str, attempts: int = 1) -> None:
        super().__init__(message)
        self.attempts = attempts


def extract_json(raw: dict[str, Any] | str) -> dict[str, Any]:
    if isinstance(raw, dict):
        return raw
    text = raw.strip()
    fence = re.search(r"```(?:json)?\s*(.*?)```", text, flags=re.S)
    if fence:
        text = fence.group(1).strip()
    if not text.startswith("{"):
        start, end = text.find("{"), text.rfind("}")
        if start != -1 and end > start:
            text = text[start : end + 1]
    obj = json.loads(text)
    if not isinstance(obj, dict):
        raise ValueError("model output is not a JSON object")
    return obj


class TriageAgent:
    def __init__(
        self,
        backend: LLMBackend,
        kb: KnowledgeBase,
        core_policy: str,
        settings: Settings | None = None,
        notifier: SlackNotifier | None = None,
        audit: AuditLog | None = None,
    ) -> None:
        self.backend = backend
        self.kb = kb
        self.settings = settings or Settings()
        self.notifier = notifier or SlackNotifier(self.settings.slack_webhook_url)
        self.audit = audit or AuditLog(self.settings.audit_log)
        self.system = build_system(core_policy)
        self.schema = llm_json_schema()

    @classmethod
    def from_settings(cls, backend: LLMBackend, settings: Settings | None = None, **kw: Any) -> "TriageAgent":
        s = settings or Settings()
        return cls(backend, KnowledgeBase.from_dir(s.kb_dir), load_core(s.kb_dir), s, **kw)

    # ------------------------------------------------------------------
    def _call_llm(self, user: str) -> tuple[LLMTriage, int, int]:
        """Returns (validated output, total latency ms, attempts). Retries once on invalid output."""
        total_ms, attempts, prompt, last_err = 0, 0, user, ""
        for _ in range(2):
            attempts += 1
            try:
                resp = self.backend.complete_json(self.system, prompt, self.schema)
            except BackendError as exc:
                raise TriageError(str(exc), attempts) from exc
            total_ms += resp.latency_ms
            try:
                return LLMTriage.model_validate(extract_json(resp.data)), total_ms, attempts
            except (ValidationError, ValueError) as exc:
                last_err = str(exc)[:800]
                prompt = user + RETRY_SUFFIX.format(error=last_err)
        raise TriageError(f"invalid model output after retry: {last_err[:300]}", attempts)

    def triage(self, ticket: Ticket) -> TriageResult:
        red = Redactor()
        subject, body = red.redact(ticket.subject), red.redact(ticket.body)
        hits = self.kb.search(f"{subject}\n{body}", k=self.settings.top_k)
        user = build_user(subject, body, ticket, hits)

        t0 = time.perf_counter()
        try:
            out, llm_ms, attempts = self._call_llm(user)
        except TriageError as exc:
            self.audit.write({"event": "triage_failed", "ticket_id": ticket.id, "subject": subject, "error": str(exc), "action": Action.human_review.value})
            raise
        retrieved_ids = {h.chunk.id for h in hits}
        cited = [c for c in dict.fromkeys(out.cited_chunks) if c in retrieved_ids]
        decision = decide(out, ticket.customer_tier, cited, self.settings)

        review = list(decision.review_reasons)
        dropped = [c for c in out.cited_chunks if c not in retrieved_ids]
        if dropped:
            review.append(f"model cited unknown chunk ids (dropped): {dropped}")

        data = out.model_dump()
        data["cited_chunks"] = cited
        redacted_draft = data["reply_draft"]
        data["reply_draft"] = red.restore(redacted_draft)  # human agent sees real values; logs do not
        result = TriageResult(
            **data,
            ticket_id=ticket.id,
            action=decision.action,
            queue=decision.queue,
            routing_reasons=decision.reasons,
            needs_human_review=decision.needs_review or bool(dropped),
            review_reasons=review,
            retrieved_chunks=[RetrievedChunk(id=h.chunk.id, title=h.chunk.title, score=round(h.score, 3)) for h in hits],
            backend=self.backend.name,
            model=self.backend.model,
            latency_ms=int((time.perf_counter() - t0) * 1000),
            attempts=attempts,
            redactions=dict(red.counts),
        )

        slack_status = None
        if result.action == Action.escalate_slack:
            slack_status = self.notifier.send(build_payload(result, ticket, subject))

        self.audit.write(
            {
                "event": "triaged",
                "ticket_id": ticket.id,
                "tier": ticket.customer_tier.value,
                "channel": ticket.channel.value,
                "subject": subject,  # redacted
                "body": body,  # redacted
                "redactions": result.redactions,
                "category": result.category.value,
                "priority": result.priority.value,
                "sentiment": result.sentiment.value,
                "confidence": result.confidence,
                "churn_risk": result.churn_risk,
                "legal_risk": result.legal_risk,
                "action": result.action.value,
                "queue": result.queue,
                "routing_reasons": result.routing_reasons,
                "review_reasons": result.review_reasons,
                "cited_chunks": result.cited_chunks,
                "reply_draft": redacted_draft,  # redacted form
                "draft_only": True,
                "slack": slack_status,
                "backend": result.backend,
                "model": result.model,
                "latency_ms": result.latency_ms,
                "attempts": attempts,
            }
        )
        return result
