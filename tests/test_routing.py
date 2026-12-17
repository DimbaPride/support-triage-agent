import pytest

from conftest import good
from triage.config import Settings
from triage.models import Action, LLMTriage, Tier
from triage.routing import decide

S = Settings(confidence_threshold=0.6, auto_reply_confidence=0.8)
CITED = ["billing-and-refunds#refund-policy"]


def d(tier="pro", cited=CITED, **over):
    return decide(LLMTriage.model_validate(good(**over)), Tier(tier), cited, S)


def test_p1_escalates():
    r = d(priority="P1", category="bug")
    assert r.action == Action.escalate_slack and "priority P1" in r.reasons


def test_outage_escalates_even_if_p2():
    assert d(category="outage", priority="P2").action == Action.escalate_slack


def test_legal_escalates():
    assert d(legal_risk=True, priority="P3", category="account").action == Action.escalate_slack


def test_churn_escalates_for_paying_tiers_only():
    assert d("business", churn_risk=True, category="billing", priority="P3").action == Action.escalate_slack
    assert d("free", churn_risk=True, category="billing", priority="P3", needs_agent_action=True).action != Action.escalate_slack


def test_low_confidence_goes_to_human_review():
    r = d(confidence=0.4)
    assert r.action == Action.human_review and r.needs_review


def test_low_confidence_escalation_still_escalates_but_flags_review():
    r = d(priority="P1", confidence=0.3)
    assert r.action == Action.escalate_slack and r.needs_review


def test_grounded_howto_is_auto_reply_draft():
    assert d(category="how-to", priority="P4").action == Action.auto_reply_draft


def test_ungrounded_howto_is_routed():
    r = d(cited=[])
    assert r.action == Action.route_to_queue and r.queue == "support"


def test_needs_agent_action_is_routed_to_billing():
    r = d(category="billing", priority="P2", needs_agent_action=True)
    assert r.action == Action.route_to_queue and r.queue == "billing"


def test_very_negative_not_auto_replied():
    assert d(sentiment="very_negative").action == Action.route_to_queue


@pytest.mark.parametrize("cat,queue", [("bug", "engineering-support"), ("feature-request", "product-feedback")])
def test_bug_and_feature_go_to_their_queues(cat, queue):
    r = d(category=cat, priority="P3")
    assert r.action == Action.route_to_queue and r.queue == queue
