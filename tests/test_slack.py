import json

import httpx

from conftest import good
from triage.models import Action, Ticket, TriageResult
from triage.slack import SlackNotifier, build_payload


def make_result(**over):
    base = good(category="outage", priority="P1", cited_chunks=["incidents-and-status#status-page-and-outages"], summary="Workspace-wide 502s.")
    base.update(over)
    return TriageResult(**base, ticket_id="T9", action=Action.escalate_slack, queue="incident-response",
                        routing_reasons=["priority P1", "category outage"], backend="fake", model="m", latency_ms=1)


def test_payload_structure_and_content():
    res = make_result()
    t = Ticket(id="T9", subject="Boards down", body="secret body text", customer_tier="business")
    p = build_payload(res, t, "Boards down")
    assert p["text"].startswith("[P1] outage escalation for ticket T9")
    flat = json.dumps(p)
    assert "priority P1" in flat and "category outage" in flat and "business" in flat
    assert "secret body text" not in flat  # customer body is never posted
    assert p["blocks"][0]["type"] == "header"
    json.dumps(p)  # serialisable


def test_dry_run_prints_exact_payload():
    out = []
    n = SlackNotifier(None, out=out.append)
    payload = {"text": "hi", "blocks": []}
    assert n.dry_run and n.send(payload) == "dry_run"
    assert json.dumps(payload, indent=2, ensure_ascii=False) in out[0]


def test_real_send_when_url_set():
    seen = {}

    def handler(request: httpx.Request):
        seen["url"], seen["body"] = str(request.url), json.loads(request.content)
        return httpx.Response(200, text="ok")

    n = SlackNotifier("https://hooks.slack.test/T/B/x", client=httpx.Client(transport=httpx.MockTransport(handler)))
    assert not n.dry_run and n.send({"text": "x"}) == "sent"
    assert seen["url"] == "https://hooks.slack.test/T/B/x" and seen["body"] == {"text": "x"}


def test_send_failure_does_not_raise():
    n = SlackNotifier("https://hooks.slack.test/x", client=httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(500))))
    assert n.send({"text": "x"}).startswith("error")
