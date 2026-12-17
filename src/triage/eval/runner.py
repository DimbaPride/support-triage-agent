from __future__ import annotations

import json
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from ..agent import TriageAgent, TriageError
from ..models import Action, Ticket


def load_dataset(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in Path(path).read_text(encoding="utf-8").splitlines() if line.strip()]


def run_one(agent: TriageAgent, item: dict[str, Any]) -> dict[str, Any]:
    ticket = Ticket.model_validate(item)
    rec: dict[str, Any] = {
        "id": item["id"],
        "tag": item.get("tag"),
        "language": item.get("language"),
        "notes": item.get("notes"),
        "subject": item.get("subject"),
        "gold": {"category": item["gold_category"], "priority": item["gold_priority"], "escalate": item["gold_escalate"]},
    }
    try:
        res = agent.triage(ticket)
        rec["ok"] = True
        rec["attempts"] = res.attempts
        rec["pred"] = {
            "category": res.category.value,
            "priority": res.priority.value,
            "escalate": res.action == Action.escalate_slack,
            "action": res.action.value,
        }
        rec["result"] = json.loads(res.model_dump_json())
    except TriageError as exc:
        rec["ok"] = False
        rec["attempts"] = exc.attempts
        rec["error"] = str(exc)
    return rec


def run_eval(
    agent: TriageAgent,
    items: list[dict[str, Any]],
    workers: int = 2,
    progress: Callable[[dict[str, Any], int, int], None] | None = None,
) -> list[dict[str, Any]]:
    workers = max(1, min(workers, 3))  # keep concurrency small
    out: list[dict[str, Any]] = []
    with ThreadPoolExecutor(max_workers=workers) as pool:
        for i, rec in enumerate(pool.map(lambda it: run_one(agent, it), items), start=1):
            out.append(rec)
            if progress:
                progress(rec, i, len(items))
    return out
