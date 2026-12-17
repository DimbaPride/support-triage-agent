from fastapi.testclient import TestClient

from conftest import good
from triage.api import create_app


def client_for(make_agent, responses, secret=None):
    agent, backend = make_agent(responses)
    return TestClient(create_app(agent, secret=secret)), backend


def test_health(make_agent):
    c, _ = client_for(make_agent, [good()])
    assert c.get("/health").json() == {"status": "ok", "backend": "fake"}


def test_post_triage_returns_result(make_agent):
    c, backend = client_for(make_agent, [good()])
    r = c.post("/triage", json={"id": "A1", "subject": "Export", "body": "How do I export a board to CSV?", "customer_tier": "pro"})
    assert r.status_code == 200
    body = r.json()
    assert body["ticket_id"] == "A1" and body["action"] == "auto_reply_draft" and body["draft_only"] is True
    assert body["category"] == "how-to" and body["cited_chunks"]


def test_helpdesk_style_payload_accepted(make_agent):
    c, _ = client_for(make_agent, [good()])
    r = c.post("/triage", json={"ticket_id": 77, "title": "Export", "description": "How do I export?", "plan": "Pro"})
    assert r.status_code == 200 and r.json()["ticket_id"] == "77"


def test_validation_error_422(make_agent):
    c, _ = client_for(make_agent, [good()])
    assert c.post("/triage", json={"id": "A1"}).status_code == 422


def test_invalid_llm_output_fails_safe_with_502(make_agent):
    c, _ = client_for(make_agent, ["garbage"])
    r = c.post("/triage", json={"id": "A1", "body": "hello"})
    assert r.status_code == 502 and r.json()["detail"]["action"] == "human_review"


def test_secret_required_when_configured(make_agent):
    c, _ = client_for(make_agent, [good()], secret="s3cret")
    payload = {"id": "A1", "body": "How do I export?"}
    assert c.post("/triage", json=payload).status_code == 401
    assert c.post("/triage", json=payload, headers={"X-Webhook-Secret": "nope"}).status_code == 401
    assert c.post("/triage", json=payload, headers={"X-Webhook-Secret": "s3cret"}).status_code == 200
