import json

import pytest

from conftest import good
from triage.agent import TriageError, extract_json
from triage.models import Action, Ticket


def test_happy_path(make_agent, ticket):
    agent, backend = make_agent([good()])
    r = agent.triage(ticket)
    assert r.action == Action.auto_reply_draft and r.draft_only is True and r.attempts == 1
    assert r.cited_chunks == ["data-export-import#exporting-a-board"]
    assert any(c.id == "data-export-import#exporting-a-board" for c in r.retrieved_chunks)
    assert len(backend.calls) == 1


def test_invalid_output_retried_once_then_ok(make_agent, ticket):
    agent, backend = make_agent([{"category": "nonsense"}, good()])
    r = agent.triage(ticket)
    assert r.attempts == 2 and len(backend.calls) == 2
    assert "rejected by the schema validator" in backend.calls[1][1]


def test_invalid_twice_raises_and_audits(make_agent, ticket, settings):
    agent, backend = make_agent(["not json at all"])
    with pytest.raises(TriageError) as ei:
        agent.triage(ticket)
    assert ei.value.attempts == 2 and len(backend.calls) == 2
    rec = json.loads(settings.audit_log.read_text().splitlines()[-1])
    assert rec["event"] == "triage_failed" and rec["action"] == "human_review"


def test_fenced_json_text_is_accepted(make_agent, ticket):
    agent, _ = make_agent(["```json\n" + json.dumps(good()) + "\n```"])
    assert agent.triage(ticket).category.value == "how-to"


def test_extract_json_helpers():
    assert extract_json('noise {"a": 1} tail') == {"a": 1}
    with pytest.raises(ValueError):
        extract_json("[1,2]")


def test_unknown_citations_dropped_and_flagged(make_agent, ticket):
    agent, _ = make_agent([good(cited_chunks=["made-up#chunk"])])
    r = agent.triage(ticket)
    assert r.cited_chunks == [] and r.needs_human_review
    assert r.action == Action.route_to_queue  # not grounded, so no auto-reply


def test_pii_never_reaches_backend_or_audit_log(make_agent, settings):
    t = Ticket(id="P1", subject="Charge on 4242 4242 4242 4242", customer_tier="pro",
               body="Mail me at jane@example.com or call +1 415 555 0134 please.")
    agent, backend = make_agent([good(reply_draft="We will write to [EMAIL_1] soon. Brightboard Support")])
    r = agent.triage(t)
    sent = " ".join(u for _, u in backend.calls)
    for secret in ("jane@example.com", "415 555", "4242 4242"):
        assert secret not in sent
    assert "[EMAIL_1]" in sent and "[PHONE_1]" in sent and "[CARD_1]" in sent
    assert "jane@example.com" in r.reply_draft  # restored for the human agent
    log = settings.audit_log.read_text()
    assert "jane@example.com" not in log and "415 555" not in log and "4242 4242" not in log
    assert r.redactions == {"EMAIL": 1, "CARD": 1, "PHONE": 1}


def test_escalation_posts_slack_dry_run_and_audits(make_agent, slack_out, settings):
    t = Ticket(id="E1", subject="Boards down", body="Nobody can load boards, 502.", customer_tier="business")
    agent, _ = make_agent([good(category="outage", priority="P1", cited_chunks=[])])
    r = agent.triage(t)
    assert r.action == Action.escalate_slack
    assert slack_out and "slack dry-run" in slack_out[0]
    rec = json.loads(settings.audit_log.read_text().splitlines()[-1])
    assert rec["slack"] == "dry_run" and rec["draft_only"] is True and rec["action"] == "escalate_slack"


def test_non_escalated_ticket_does_not_post_slack(make_agent, slack_out, ticket):
    make_agent([good()])[0].triage(ticket)
    assert slack_out == []


def test_result_serialises(make_agent, ticket):
    r = make_agent([good()])[0].triage(ticket)
    assert json.loads(r.model_dump_json())["draft_only"] is True
