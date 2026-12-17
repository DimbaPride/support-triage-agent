from __future__ import annotations

import copy
from pathlib import Path

import pytest

from triage.agent import TriageAgent
from triage.audit import AuditLog
from triage.backends.base import LLMResponse
from triage.config import Settings
from triage.kb import KnowledgeBase, load_core
from triage.models import Ticket
from triage.slack import SlackNotifier

KB_DIR = Path(__file__).resolve().parents[1] / "kb"

GOOD = {
    "language": "en",
    "category": "how-to",
    "priority": "P4",
    "sentiment": "neutral",
    "effort_score": 2,
    "effort_reason": "First contact, simple question.",
    "churn_risk": False,
    "legal_risk": False,
    "needs_agent_action": False,
    "confidence": 0.93,
    "summary": "Customer asks how to export a board to CSV.",
    "rationale": "Plain how-to question about export.",
    "reply_draft": "Hi! Open the board, then the three-dot menu > Export > CSV. Brightboard Support",
    "cited_chunks": ["data-export-import#exporting-a-board"],
}


def good(**over):
    d = copy.deepcopy(GOOD)
    d.update(over)
    return d


class FakeBackend:
    name = "fake"
    model = "fake-model"

    def __init__(self, responses):
        self.responses = list(responses)
        self.calls: list[tuple[str, str]] = []

    def complete_json(self, system, user, schema):
        self.calls.append((system, user))
        r = self.responses.pop(0) if len(self.responses) > 1 else self.responses[0]
        return LLMResponse(r, 5, self.model)


@pytest.fixture
def kb():
    return KnowledgeBase.from_dir(KB_DIR)


@pytest.fixture
def settings(tmp_path):
    return Settings(backend="fake", audit_log=tmp_path / "audit.jsonl", kb_dir=KB_DIR, slack_webhook_url=None)


@pytest.fixture
def slack_out():
    return []


@pytest.fixture
def make_agent(kb, settings, slack_out):
    def _make(responses):
        backend = FakeBackend(responses)
        agent = TriageAgent(
            backend, kb, load_core(KB_DIR), settings,
            notifier=SlackNotifier(None, out=slack_out.append),
            audit=AuditLog(settings.audit_log),
        )
        return agent, backend

    return _make


@pytest.fixture
def ticket():
    return Ticket(id="X1", subject="Export board", body="How do I export my board to CSV?", customer_tier="pro")
