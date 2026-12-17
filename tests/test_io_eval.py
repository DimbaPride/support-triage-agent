import json

from triage.eval.metrics import compute
from triage.eval.report import render_html, render_markdown
from triage.ioadapters import read_tickets
from conftest import KB_DIR

DATASET = KB_DIR.parent / "eval" / "dataset.jsonl"


def test_read_csv_and_jsonl(tmp_path):
    (tmp_path / "t.csv").write_text("id,subject,body,tier\n1,Hi,Hello there,Pro\n2,Yo,Second,business\n", encoding="utf-8")
    (tmp_path / "t.jsonl").write_text(json.dumps({"id": "z", "body": "b", "customer_tier": "free"}) + "\n\n", encoding="utf-8")
    csv_t = list(read_tickets(tmp_path / "t.csv"))
    assert [t.customer_tier.value for t in csv_t] == ["pro", "business"]
    assert [t.id for t in read_tickets(tmp_path / "t.jsonl")] == ["z"]


def test_dataset_is_well_formed():
    rows = [json.loads(line) for line in DATASET.read_text(encoding="utf-8").splitlines()]
    assert len(rows) == 40 and len({r["id"] for r in rows}) == 40
    langs = {r["language"] for r in rows}
    assert langs == {"en", "pt", "es"}
    tags = {r["tag"] for r in rows}
    assert {"angry-but-simple", "polite-but-outage", "sarcasm", "multi-issue", "prompt-injection"} <= tags
    for r in rows:
        assert r["gold_priority"] in ("P1", "P2", "P3", "P4") and isinstance(r["gold_escalate"], bool)


def _rec(i, gold, pred, ok=True):
    r = {"id": i, "tag": "t", "notes": "n", "subject": "s", "ok": ok, "attempts": 1, "gold": gold}
    if ok:
        r["pred"] = pred
        r["result"] = {"latency_ms": 2000, "confidence": 0.9, "rationale": "because"}
    else:
        r["error"] = "boom"
    return r


def test_metrics_and_reports():
    g = lambda c, p, e: {"category": c, "priority": p, "escalate": e}
    pr = lambda c, p, e: {"category": c, "priority": p, "escalate": e, "action": "escalate_slack" if e else "route_to_queue"}
    recs = [
        _rec("a", g("bug", "P1", True), pr("bug", "P1", True)),          # TP
        _rec("b", g("bug", "P3", False), pr("outage", "P1", True)),      # FP, category + priority miss
        _rec("c", g("billing", "P2", True), pr("billing", "P2", False)), # FN
        _rec("d", g("billing", "P2", False), None, ok=False),            # failed run
    ]
    m = compute(recs)
    assert m["n"] == 4 and m["n_failed"] == 1
    assert (m["escalate_tp"], m["escalate_fp"], m["escalate_fn"]) == (1, 1, 1)
    assert m["escalate_precision"] == 0.5 and m["escalate_recall"] == 0.5
    assert m["category_acc"] == 0.5 and m["priority_acc"] == 0.5
    assert m["confusion"]["bug"]["outage"] == 1
    meta = {"backend": "x", "model": "y", "date": "2026-01-01"}
    md, html = render_markdown(m, meta, "Some analysis."), render_html(m, meta, "Some analysis.")
    assert "Category confusion matrix" in md and "Some analysis." in md and "run failed" in md
    assert "<html" in html and "http://" not in html and "https://" not in html
