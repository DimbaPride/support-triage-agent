import json

import pytest
from pydantic import ValidationError

from conftest import good
from triage.models import LLMTriage, Ticket, llm_json_schema


def test_valid_output_parses():
    t = LLMTriage.model_validate(good())
    assert t.category.value == "how-to" and t.priority.value == "P4"


@pytest.mark.parametrize(
    "over",
    [
        {"category": "sales"},
        {"priority": "P5"},
        {"effort_score": 6},
        {"effort_score": 0},
        {"confidence": 1.2},
        {"churn_risk": "maybe"},
        {"extra_field": 1},
        {"reply_draft": ""},
    ],
)
def test_invalid_output_rejected(over):
    with pytest.raises(ValidationError):
        LLMTriage.model_validate(good(**over))


def test_missing_field_rejected():
    d = good()
    del d["sentiment"]
    with pytest.raises(ValidationError):
        LLMTriage.model_validate(d)


def test_json_schema_is_self_contained_and_strict():
    s = llm_json_schema()
    dumped = json.dumps(s)
    assert "$ref" not in dumped and "$defs" not in dumped
    assert s["additionalProperties"] is False
    assert s["properties"]["category"]["enum"] == ["billing", "bug", "how-to", "account", "feature-request", "outage"]
    assert set(s["required"]) >= {"category", "priority", "reply_draft", "confidence"}


def test_ticket_accepts_helpdesk_aliases():
    t = Ticket.model_validate({"ticket_id": 4521, "title": "Hi", "description": "Body", "plan": "Business", "channel": "Twitter"})
    assert (t.id, t.subject, t.body, t.customer_tier.value, t.channel.value) == ("4521", "Hi", "Body", "business", "other")


def test_ticket_requires_body_and_valid_tier():
    with pytest.raises(ValidationError):
        Ticket(id="1", body="")
    with pytest.raises(ValidationError):
        Ticket(id="1", body="x", customer_tier="platinum")
