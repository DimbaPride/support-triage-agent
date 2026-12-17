from __future__ import annotations

import statistics
from typing import Any

CATEGORIES = ["billing", "bug", "how-to", "account", "feature-request", "outage"]
PRIORITIES = ["P1", "P2", "P3", "P4"]


def _p(vals: list[float], q: float) -> float:
    vals = sorted(vals)
    if not vals:
        return 0.0
    idx = min(len(vals) - 1, round(q * (len(vals) - 1)))
    return vals[idx]


def compute(records: list[dict[str, Any]]) -> dict[str, Any]:
    n = len(records)
    ok = [r for r in records if r["ok"]]
    cat_hit = [r for r in ok if r["pred"]["category"] == r["gold"]["category"]]
    pri_hit = [r for r in ok if r["pred"]["priority"] == r["gold"]["priority"]]
    pri_near = [r for r in ok if abs(int(r["pred"]["priority"][1]) - int(r["gold"]["priority"][1])) <= 1]
    esc_hit = [r for r in ok if r["pred"]["escalate"] == r["gold"]["escalate"]]
    tp = sum(1 for r in ok if r["pred"]["escalate"] and r["gold"]["escalate"])
    fp = sum(1 for r in ok if r["pred"]["escalate"] and not r["gold"]["escalate"])
    fn = sum(1 for r in ok if not r["pred"]["escalate"] and r["gold"]["escalate"])
    fn += sum(1 for r in records if not r["ok"] and r["gold"]["escalate"])  # failed runs are misses
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0

    confusion = {g: {p: 0 for p in CATEGORIES} for g in CATEGORIES}
    for r in ok:
        confusion[r["gold"]["category"]][r["pred"]["category"]] += 1

    lat = [r["result"]["latency_ms"] / 1000 for r in ok]
    actions: dict[str, int] = {}
    for r in ok:
        actions[r["pred"]["action"]] = actions.get(r["pred"]["action"], 0) + 1

    def all_right(r: dict[str, Any]) -> bool:
        return r["ok"] and r["pred"]["category"] == r["gold"]["category"] and r["pred"]["priority"] == r["gold"]["priority"] and r["pred"]["escalate"] == r["gold"]["escalate"]

    right_conf = [r["result"]["confidence"] for r in ok if all_right(r)]
    wrong_conf = [r["result"]["confidence"] for r in ok if not all_right(r)]
    misses = [r for r in records if not all_right(r)]

    return {
        "n": n,
        "n_ok": len(ok),
        "n_failed": n - len(ok),
        "llm_calls": sum(r.get("attempts", 1) for r in records),
        "retries": sum(max(0, r.get("attempts", 1) - 1) for r in records),
        "category_acc": len(cat_hit) / n if n else 0,
        "priority_acc": len(pri_hit) / n if n else 0,
        "priority_within1": len(pri_near) / n if n else 0,
        "escalate_acc": len(esc_hit) / n if n else 0,
        "escalate_tp": tp, "escalate_fp": fp, "escalate_fn": fn,
        "escalate_precision": precision, "escalate_recall": recall, "escalate_f1": f1,
        "all_three_right": sum(1 for r in records if all_right(r)) / n if n else 0,
        "latency_avg_s": statistics.mean(lat) if lat else 0,
        "latency_median_s": statistics.median(lat) if lat else 0,
        "latency_p95_s": _p(lat, 0.95),
        "confusion": confusion,
        "actions": actions,
        "conf_when_right": statistics.mean(right_conf) if right_conf else None,
        "conf_when_wrong": statistics.mean(wrong_conf) if wrong_conf else None,
        "misses": misses,
    }


def miss_fields(r: dict[str, Any]) -> list[str]:
    if not r["ok"]:
        return ["run failed"]
    out = []
    for f in ("category", "priority", "escalate"):
        if r["pred"][f] != r["gold"][f]:
            out.append(f"{f}: gold {r['gold'][f]} / got {r['pred'][f]}")
    return out
