"""FastAPI webhook: POST /triage accepts a ticket and returns the triage result (draft only)."""
from __future__ import annotations

import hmac
import os

from fastapi import Depends, FastAPI, Header, HTTPException

from .agent import TriageAgent, TriageError
from .config import Settings
from .models import Ticket, TriageResult


def create_app(agent: TriageAgent | None = None, secret: str | None = None) -> FastAPI:
    app = FastAPI(title="Support Triage Agent", version="0.1.0")
    state: dict = {"agent": agent}
    secret = secret if secret is not None else (os.environ.get("WEBHOOK_SECRET") or None)

    def get_agent() -> TriageAgent:
        if state["agent"] is None:  # lazy: build from env on first request
            from .backends import get_backend

            state["agent"] = TriageAgent.from_settings(get_backend(), Settings())
        return state["agent"]

    def check_secret(x_webhook_secret: str | None = Header(default=None)) -> None:
        if secret and not hmac.compare_digest(x_webhook_secret or "", secret):
            raise HTTPException(status_code=401, detail="invalid or missing X-Webhook-Secret")

    @app.get("/health")
    def health() -> dict:
        a = state["agent"]
        return {"status": "ok", "backend": a.backend.name if a else os.environ.get("LLM_BACKEND", "anthropic")}

    @app.post("/triage", response_model=TriageResult, dependencies=[Depends(check_secret)])
    def triage(ticket: Ticket) -> TriageResult:
        try:
            return get_agent().triage(ticket)
        except TriageError as exc:
            # Fail safe: tell the helpdesk to leave the ticket for a human.
            raise HTTPException(status_code=502, detail={"action": "human_review", "error": str(exc)}) from exc

    return app
