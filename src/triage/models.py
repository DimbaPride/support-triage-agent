"""Pydantic v2 models: incoming ticket, the LLM's strict output, and the final triage result."""
from __future__ import annotations

from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class Category(StrEnum):
    billing = "billing"
    bug = "bug"
    how_to = "how-to"
    account = "account"
    feature_request = "feature-request"
    outage = "outage"


class Priority(StrEnum):
    P1 = "P1"
    P2 = "P2"
    P3 = "P3"
    P4 = "P4"


class Sentiment(StrEnum):
    very_negative = "very_negative"
    negative = "negative"
    neutral = "neutral"
    positive = "positive"


class Tier(StrEnum):
    free = "free"
    pro = "pro"
    business = "business"
    enterprise = "enterprise"


class Channel(StrEnum):
    email = "email"
    chat = "chat"
    web = "web"
    social = "social"
    other = "other"


class Action(StrEnum):
    auto_reply_draft = "auto_reply_draft"
    route_to_queue = "route_to_queue"
    escalate_slack = "escalate_slack"
    human_review = "human_review"


class Ticket(BaseModel):
    """An incoming support ticket. Accepts common helpdesk field names as aliases."""

    model_config = ConfigDict(extra="ignore", str_strip_whitespace=True)

    id: str
    subject: str = ""
    body: str = Field(min_length=1)
    customer_tier: Tier = Tier.free
    channel: Channel = Channel.email
    customer_name: str | None = None
    customer_email: str | None = None
    created_at: str | None = None

    @model_validator(mode="before")
    @classmethod
    def _aliases(cls, data: Any) -> Any:
        if not isinstance(data, dict):
            return data
        data = dict(data)
        for target, names in {
            "id": ("ticket_id", "ticketId"),
            "subject": ("title", "ticket_subject"),
            "body": ("description", "message", "text", "content"),
            "customer_tier": ("tier", "plan"),
            "customer_name": ("requester_name", "name"),
            "customer_email": ("requester_email", "email"),
        }.items():
            if target not in data:
                for n in names:
                    if data.get(n) not in (None, ""):
                        data[target] = data[n]
                        break
        if "id" in data and data["id"] is not None:
            data["id"] = str(data["id"])
        return data

    @field_validator("customer_tier", mode="before")
    @classmethod
    def _tier(cls, v: Any) -> Any:
        return v.strip().lower() if isinstance(v, str) else v

    @field_validator("channel", mode="before")
    @classmethod
    def _channel(cls, v: Any) -> Any:
        if isinstance(v, str):
            v = v.strip().lower()
            return v if v in Channel._value2member_map_ else "other"
        return v


class LLMTriage(BaseModel):
    """Strict structure the LLM must return (validated; one retry on failure)."""

    model_config = ConfigDict(extra="forbid")

    language: str = Field(description="ISO 639-1 code of the language the customer wrote in, e.g. 'en', 'pt', 'es'.", min_length=2, max_length=5)
    category: Category = Field(description="Exactly one category from the triage policy.")
    priority: Priority = Field(description="P1 critical, P2 high, P3 normal, P4 low, per the triage policy.")
    sentiment: Sentiment
    effort_score: int = Field(ge=1, le=5, description="Customer effort 1 (effortless) to 5 (very high effort already spent).")
    effort_reason: str = Field(min_length=3, max_length=300, description="One line justifying the effort score, based only on the ticket.")
    churn_risk: bool = Field(description="Paying customer states intent to cancel, leave, switch or not renew (never true for Free tier).")
    legal_risk: bool = Field(description="Lawyer/lawsuit/regulator/SLA-breach/chargeback threat or a formal GDPR/CCPA data-subject request.")
    needs_agent_action: bool = Field(description="A human must act in a system (refund, restore data, investigate, reset 2FA...) before this is solved.")
    confidence: float = Field(ge=0, le=1, description="Confidence that category and priority are correct.")
    summary: str = Field(min_length=3, max_length=400, description="One-sentence English summary for the internal queue.")
    rationale: str = Field(min_length=3, max_length=500, description="Short English reason for the category and priority chosen.")
    reply_draft: str = Field(min_length=1, max_length=3000, description="Reply draft in the customer's language, following the reply style guide and only the supplied knowledge-base facts.")
    cited_chunks: list[str] = Field(default_factory=list, description="Ids of the supplied knowledge-base chunks the draft relies on. Empty if none.")


class RetrievedChunk(BaseModel):
    id: str
    title: str
    score: float


class TriageResult(LLMTriage):
    """Final result: LLM analysis plus deterministic routing and run metadata."""

    ticket_id: str
    action: Action
    queue: str | None = None
    routing_reasons: list[str] = Field(default_factory=list)
    needs_human_review: bool = False
    review_reasons: list[str] = Field(default_factory=list)
    retrieved_chunks: list[RetrievedChunk] = Field(default_factory=list)
    backend: str
    model: str
    latency_ms: int
    attempts: int = 1
    redactions: dict[str, int] = Field(default_factory=dict)
    draft_only: Literal[True] = True  # the agent never sends anything to the customer


def _inline(node: Any, defs: dict[str, Any]) -> Any:
    if isinstance(node, list):
        return [_inline(n, defs) for n in node]
    if not isinstance(node, dict):
        return node
    if "$ref" in node:
        target = defs[node["$ref"].split("/")[-1]]
        merged = {**_inline(target, defs), **{k: _inline(v, defs) for k, v in node.items() if k != "$ref"}}
        return merged
    if "allOf" in node and len(node["allOf"]) == 1:
        rest = {k: v for k, v in node.items() if k != "allOf"}
        return {**_inline(node["allOf"][0], defs), **_inline(rest, defs)}
    return {k: _inline(v, defs) for k, v in node.items() if k != "$defs"}


def llm_json_schema() -> dict[str, Any]:
    """Self-contained JSON schema (no $ref) for LLMTriage, usable for tool use / --json-schema."""
    schema = LLMTriage.model_json_schema()
    out = _inline(schema, schema.get("$defs", {}))
    out.pop("title", None)
    return out
