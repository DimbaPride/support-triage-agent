"""Command line: `triage run FILE`, `triage one`, `triage serve`."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .agent import TriageAgent, TriageError
from .backends import get_backend
from .config import Settings
from .ioadapters import read_tickets
from .models import Ticket


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(prog="triage", description="Support-ticket triage agent (draft-only)")
    ap.add_argument("--backend", help="anthropic | claude_code (default: env LLM_BACKEND)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="triage every ticket in a CSV/JSONL file")
    r.add_argument("file")
    r.add_argument("--out", help="write results as JSONL")
    o = sub.add_parser("one", help="triage a single ticket given on the command line")
    o.add_argument("--subject", default="")
    o.add_argument("--body", required=True)
    o.add_argument("--tier", default="free")
    s = sub.add_parser("serve", help="run the webhook API")
    s.add_argument("--host", default="127.0.0.1")
    s.add_argument("--port", type=int, default=8000)
    args = ap.parse_args(argv)

    if args.cmd == "serve":
        import os

        import uvicorn

        if args.backend:
            os.environ["LLM_BACKEND"] = args.backend
        uvicorn.run("triage.api:create_app", factory=True, host=args.host, port=args.port)
        return 0

    agent = TriageAgent.from_settings(get_backend(args.backend), Settings())
    if args.cmd == "one":
        tickets = [Ticket(id="cli-1", subject=args.subject, body=args.body, customer_tier=args.tier)]
    else:
        tickets = list(read_tickets(args.file))
    out = open(args.out, "w", encoding="utf-8") if getattr(args, "out", None) else None
    failures = 0
    for t in tickets:
        try:
            res = agent.triage(t)
            line = res.model_dump_json()
            print(f"{t.id}: {res.category.value} {res.priority.value} -> {res.action.value}", file=sys.stderr)
        except TriageError as exc:
            failures += 1
            line = json.dumps({"ticket_id": t.id, "action": "human_review", "error": str(exc)})
            print(f"{t.id}: FAILED -> human_review ({exc})", file=sys.stderr)
        if out:
            out.write(line + "\n")
        else:
            print(json.dumps(json.loads(line), indent=2, ensure_ascii=False))
    if out:
        out.close()
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
