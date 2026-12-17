"""python -m triage.eval  -> runs the agent over eval/dataset.jsonl and writes eval/report.{md,html}."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from ..agent import TriageAgent
from ..audit import AuditLog
from ..backends import get_backend
from ..config import PROJECT_ROOT, Settings
from ..slack import SlackNotifier
from .metrics import compute
from .report import default_meta, write_reports
from .runner import load_dataset, run_eval


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m triage.eval")
    ap.add_argument("--backend", default="claude_code", help="claude_code (default) or anthropic")
    ap.add_argument("--dataset", default=str(PROJECT_ROOT / "eval" / "dataset.jsonl"))
    ap.add_argument("--out-dir", default=str(PROJECT_ROOT / "eval"))
    ap.add_argument("--workers", type=int, default=2, help="concurrent tickets (max 3)")
    ap.add_argument("--limit", type=int, help="only the first N tickets (smoke test)")
    ap.add_argument("--report-only", action="store_true", help="re-render reports from eval/results.jsonl without calling the LLM")
    args = ap.parse_args(argv)

    out_dir = Path(args.out_dir)
    results_path = out_dir / "results.jsonl"
    analysis_path = out_dir / "analysis.md"

    if args.report_only:
        meta = json.loads((out_dir / "run_meta.json").read_text(encoding="utf-8"))
        records = [json.loads(line) for line in results_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    else:
        settings = Settings()
        backend = get_backend(args.backend)
        agent = TriageAgent.from_settings(
            backend,
            settings,
            notifier=SlackNotifier(None, out=lambda s: None),  # dry-run, silent during evals
            audit=AuditLog(None),
        )
        items = load_dataset(Path(args.dataset))
        if args.limit:
            items = items[: args.limit]

        def progress(rec, i, n):
            status = "ok" if rec["ok"] else "FAILED"
            extra = f"{rec['pred']['category']}/{rec['pred']['priority']} {rec['pred']['action']}" if rec["ok"] else rec["error"][:80]
            print(f"[{i}/{n}] {rec['id']} {status} {extra}", file=sys.stderr, flush=True)

        records = run_eval(agent, items, workers=args.workers, progress=progress)
        out_dir.mkdir(parents=True, exist_ok=True)
        results_path.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in records) + "\n", encoding="utf-8")
        meta = default_meta(backend.name, backend.model)
        (out_dir / "run_meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")

    m = compute(records)
    analysis = analysis_path.read_text(encoding="utf-8") if analysis_path.exists() else None
    write_reports(m, meta, out_dir, analysis)
    print(
        f"category {m['category_acc']:.1%} | priority {m['priority_acc']:.1%} | escalation P {m['escalate_precision']:.1%} "
        f"R {m['escalate_recall']:.1%} | failed {m['n_failed']} | calls {m['llm_calls']} | avg latency {m['latency_avg_s']:.1f}s",
        file=sys.stderr,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
