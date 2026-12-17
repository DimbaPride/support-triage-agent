"""Deterministic routing. The LLM supplies labels and flags; plain, auditable code decides the action."""
from __future__ import annotations

from dataclasses import dataclass, field

from .config import Settings
from .models import Action, Category, LLMTriage, Priority, Sentiment, Tier

QUEUES = {
    Category.billing: "billing",
    Category.bug: "engineering-support",
    Category.how_to: "support",
    Category.account: "account-support",
    Category.feature_request: "product-feedback",
    Category.outage: "incident-response",
}


@dataclass
class Decision:
    action: Action
    queue: str | None
    reasons: list[str] = field(default_factory=list)
    needs_review: bool = False
    review_reasons: list[str] = field(default_factory=list)


def escalation_reasons(t: LLMTriage, tier: Tier) -> list[str]:
    reasons = []
    if t.priority == Priority.P1:
        reasons.append("priority P1")
    if t.category == Category.outage:
        reasons.append("category outage")
    if t.legal_risk:
        reasons.append("legal risk (legal threat or formal data-subject request)")
    if t.churn_risk and tier != Tier.free:
        reasons.append(f"churn risk on paying tier ({tier.value})")
    return reasons


def decide(t: LLMTriage, tier: Tier, valid_citations: list[str], settings: Settings) -> Decision:
    queue = QUEUES[t.category]
    esc = escalation_reasons(t, tier)
    low_conf = t.confidence < settings.confidence_threshold

    if esc:
        d = Decision(Action.escalate_slack, queue, esc)
        if low_conf:
            d.needs_review = True
            d.review_reasons.append(f"low confidence ({t.confidence:.2f}) on an escalated ticket")
        return d

    if low_conf:
        return Decision(
            Action.human_review,
            queue,
            [f"confidence {t.confidence:.2f} below threshold {settings.confidence_threshold:.2f}"],
            needs_review=True,
            review_reasons=["low confidence"],
        )

    grounded = bool(valid_citations)
    calm = t.sentiment != Sentiment.very_negative
    if (
        not t.needs_agent_action
        and grounded
        and calm
        and t.priority in (Priority.P3, Priority.P4)
        and t.confidence >= settings.auto_reply_confidence
        and t.category in (Category.how_to, Category.account, Category.billing)
    ):
        return Decision(Action.auto_reply_draft, queue, ["reply fully answerable from cited knowledge-base chunks"])

    why = []
    if t.needs_agent_action:
        why.append("needs a human action")
    if not grounded:
        why.append("draft not grounded in a knowledge-base chunk")
    if not calm:
        why.append("customer very upset")
    if t.category in (Category.bug, Category.feature_request):
        why.append(f"category {t.category.value} goes to its team")
    if t.priority in (Priority.P1, Priority.P2):
        why.append(f"priority {t.priority.value}")
    if t.confidence < settings.auto_reply_confidence:
        why.append("confidence below auto-reply threshold")
    return Decision(Action.route_to_queue, queue, why or ["default routing"])
