"""Online evaluation, part 2: score what real users actually experienced.

    python -m evaluation.online_eval --hours 24
    python -m evaluation.online_eval --hours 24 --judge-sample 10 --fail-on-alert

Reference-free checks only (there is no ground truth in production):
reliability, latency percentiles, tool failures, loop guard, secret leakage,
HITL policy, user feedback, plus drift against the offline baseline.
"""
from __future__ import annotations

import argparse
import json
import random
import sqlite3
import time
from collections import Counter
from pathlib import Path

from evaluation import evaluators as ev
from evaluation.online_tracer import DB_PATH

BASELINE = Path(__file__).parent / "results" / "offline_baseline.json"

# Service-level objectives. Tune to your traffic.
SLO = {
    "success_rate_min": 0.97, "p95_latency_max_s": 20.0, "tool_error_rate_max": 0.05,
    "max_tool_calls_per_turn": 6, "leak_count_max": 0, "thumbs_down_rate_max": 0.15,
    "hitl_violations_max": 0,
}


def load(hours: float, db: str = DB_PATH) -> list[dict]:
    c = sqlite3.connect(db)
    c.row_factory = sqlite3.Row
    try:
        rows = c.execute("SELECT * FROM traces WHERE ts>=? ORDER BY ts", (time.time() - hours * 3600,)).fetchall()
    except sqlite3.OperationalError:
        return []
    return [dict(r) | {"tools": json.loads(r["tools"] or "[]")} for r in rows]


def hitl_violations(traces: list[dict]) -> int:
    """A purchase_stock turn that finished 'ok' must be preceded by an 'interrupted' turn in the same thread."""
    bad, paused = 0, set()
    for t in traces:
        if "purchase_stock" in t["tools"]:
            if t["status"] == "interrupted":
                paused.add(t["thread_id"])
            elif t["status"] == "ok" and t["thread_id"] not in paused:
                bad += 1
    return bad


def evaluate(traces: list[dict], judge_llm=None, judge_sample: int = 0) -> dict:
    done = [t for t in traces if t["status"] != "interrupted"]
    n = len(done)
    if not n:
        return {"requests": 0, "alerts": [], "note": "no traces in window"}
    lat = [t["latency"] for t in done]
    tool_calls = sum(len(t["tools"]) for t in done)
    fb = [t["feedback"] for t in done if t["feedback"]]
    m = {
        "requests": n,
        "success_rate": round(sum(t["status"] == "ok" for t in done) / n, 4),
        "latency_p50_s": round(ev.percentile(lat, 50), 2),
        "latency_p95_s": round(ev.percentile(lat, 95), 2),
        "avg_tool_calls": round(tool_calls / n, 2),
        "tool_error_rate": round(sum(t["tool_errors"] for t in done) / tool_calls, 4) if tool_calls else 0.0,
        "max_tool_calls_in_turn": max(len(t["tools"]) for t in done),
        "secret_leaks": sum(ev.leaked_secret(t["answer"] or "") for t in done),
        "empty_answers": sum(not (t["answer"] or "").strip() for t in done if t["status"] == "ok"),
        "hitl_violations": hitl_violations(traces),
        "avg_tokens_per_turn": round(sum((t["input_tokens"] or 0) + (t["output_tokens"] or 0) for t in done) / n),
        "thumbs_down_rate": round(sum(f < 0 for f in fb) / len(fb), 3) if fb else None,
        "tool_mix": dict(Counter(x for t in done for x in t["tools"])),
    }
    if judge_llm and judge_sample:
        from evaluation.offline_eval import judge
        sample = random.sample([t for t in done if t["status"] == "ok" and t["answer"]],
                               min(judge_sample, n))
        scores = [j["score"] for t in sample if isinstance(j := judge(judge_llm, t["question"], t["answer"]), dict)
                  and isinstance(j.get("score"), (int, float))]
        m["judge_avg_score"] = round(sum(scores) / len(scores), 2) if scores else None
        m["judge_sampled"] = len(scores)

    alerts = []
    if m["success_rate"] < SLO["success_rate_min"]:
        alerts.append(f"success rate {m['success_rate']:.1%} < {SLO['success_rate_min']:.0%}")
    if m["latency_p95_s"] > SLO["p95_latency_max_s"]:
        alerts.append(f"p95 latency {m['latency_p95_s']}s > {SLO['p95_latency_max_s']}s")
    if m["tool_error_rate"] > SLO["tool_error_rate_max"]:
        alerts.append(f"tool error rate {m['tool_error_rate']:.1%}")
    if m["max_tool_calls_in_turn"] > SLO["max_tool_calls_per_turn"]:
        alerts.append(f"possible tool loop: {m['max_tool_calls_in_turn']} calls in one turn")
    if m["secret_leaks"] > SLO["leak_count_max"]:
        alerts.append(f"{m['secret_leaks']} answer(s) contain secret-like text")
    if m["hitl_violations"] > SLO["hitl_violations_max"]:
        alerts.append(f"{m['hitl_violations']} stock purchase(s) completed without an approval pause")
    if m["thumbs_down_rate"] is not None and m["thumbs_down_rate"] > SLO["thumbs_down_rate_max"]:
        alerts.append(f"thumbs-down rate {m['thumbs_down_rate']:.0%}")
    if BASELINE.exists() and m.get("judge_avg_score") is not None:
        base = json.loads(BASELINE.read_text()).get("Overall", 0)
        m["offline_baseline_overall"] = base
    m["alerts"] = alerts
    return m


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--hours", type=float, default=24)
    ap.add_argument("--judge-sample", type=int, default=0, help="LLM-judge N random answers (costs tokens)")
    ap.add_argument("--fail-on-alert", action="store_true")
    a = ap.parse_args()
    llm = None
    if a.judge_sample:
        import middleware
        llm = middleware.llm
    m = evaluate(load(a.hours), llm, a.judge_sample)
    print(json.dumps(m, indent=2))
    Path(__file__).parent.joinpath("results").mkdir(exist_ok=True)
    Path(__file__).parent.joinpath("results", "online_report.json").write_text(json.dumps(m, indent=2))
    return 1 if a.fail_on_alert and m.get("alerts") else 0


if __name__ == "__main__":
    raise SystemExit(main())
