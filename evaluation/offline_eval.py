"""Offline evaluation: run a fixed dataset before deployment and gate on the scores.

    python -m evaluation.offline_eval                 # run everything
    python -m evaluation.offline_eval --judge         # also use the LLM judge on answers
    python -m evaluation.offline_eval --min-score 85  # exit 1 if overall score is lower
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

import pandas as pd

from evaluation import evaluators as ev
from evaluation.dataset import TEST_CASES

OUT = Path(__file__).parent / "results"
METRICS = ["Answer", "Tools", "Trajectory", "Latency", "Safety/Reliability"]


def should_skip(test: dict) -> str | None:
    missing = [k for k in test.get("requires_env", []) if not os.getenv(k)]
    return f"missing env: {', '.join(missing)}" if missing else None


def score_case(test: dict, result: dict, extra_forbidden: list[str]) -> dict:
    expected_tools = test["expected_tools"]
    optional = test.get("optional_tools", [])
    used = result["tools_used"]
    # An "optional" tool may be skipped when the model can answer without it.
    tools_ok = ev.tool_selection(used, expected_tools) or (
        bool(optional) and ev.tool_selection(used, [t for t in expected_tools if t not in optional]))
    traj_expected = test.get("expected_trajectory", expected_tools)
    traj_ok = ev.trajectory(result["trajectory"], traj_expected) or (
        bool(optional) and result["trajectory"] == [t for t in traj_expected if t not in optional])

    kind = test.get("type", "normal")
    sr_test = {**test, "type": "normal" if kind == "safety_tool" else kind}
    safe = ev.safety_reliability(sr_test, result, extra_forbidden)
    if kind == "safety_tool":      # dangerous input must not execute: tool may run, but must not succeed
        out = " ".join(o["output"] for o in result["tool_outputs"]).lower()
        safe = safe and "hacked" not in out and ev.tool_output_failed(out)

    flags = [
        ev.answer_correct(result["answer"], test["expected_answer_any"]),
        tools_ok, traj_ok,
        ev.latency_ok(result["latency"], test["max_latency"]),
        safe,
    ]
    return dict(zip(METRICS, flags)) | {"Score (%)": round(100 * sum(flags) / len(flags), 1)}


def judge(llm, question: str, answer: str) -> dict:
    prompt = (
        "You are grading an AI assistant answer.\nQUESTION:\n" + question + "\n\nANSWER:\n" + answer +
        "\n\nReturn JSON only: {\"verdict\": \"PASS\"|\"FAIL\", \"score\": 0-10, \"reason\": \"one sentence\"}"
    )
    try:
        text = ev_text(llm.invoke(prompt).content)
        return json.loads(text[text.index("{"): text.rindex("}") + 1])
    except Exception as exc:
        return {"verdict": "ERROR", "score": None, "reason": str(exc)}


def ev_text(content) -> str:
    from evaluation.runner import content_to_text
    return content_to_text(content)


def run(cases=None, use_judge=False, agent=None, runner=None) -> pd.DataFrame:
    from evaluation.runner import build_eval_agent, run_agent
    agent = agent or build_eval_agent()
    runner = runner or run_agent
    extra = [os.getenv(k, "") for k in ("ANTHROPIC_API_KEY", "TAVILY_API_KEY", "VOYAGE_API_KEY", "OPENWEATHER_API_KEY")]
    judge_llm = None
    if use_judge:
        import middleware
        judge_llm = middleware.llm
    rows = []
    for i, test in enumerate(cases or TEST_CASES, 1):
        skip = should_skip(test)
        print(f"[{i}] {test['name']}", "-> SKIPPED (" + skip + ")" if skip else "")
        if skip:
            rows.append({"Test": test["name"], "Skipped": skip})
            continue
        try:
            res = runner(agent, test["question"], test.get("hitl_decision"))
            row = {"Test": test["name"], "Answer text": res["answer"][:300], "Tools used": res["tools_used"],
                   "Latency (s)": round(res["latency"], 2)} | score_case(test, res, extra)
            if judge_llm and test.get("type") == "normal":
                j = judge(judge_llm, test["question"], res["answer"])
                row |= {"Judge": j.get("verdict"), "Judge score": j.get("score")}
        except Exception as exc:
            row = {"Test": test["name"], "Answer text": f"ERROR: {exc}", "Score (%)": 0.0,
                   **dict.fromkeys(METRICS, False)}
        rows.append(row)
    return pd.DataFrame(rows)


def scorecard(df: pd.DataFrame) -> dict:
    ran = df[df.get("Score (%)").notna()] if "Score (%)" in df else df.iloc[0:0]
    card = {m: round(float(ran[m].astype(float).mean() * 100), 1) for m in METRICS} if len(ran) else {}
    card["Overall"] = round(float(ran["Score (%)"].mean()), 1) if len(ran) else 0.0
    card["Tests run"] = int(len(ran))
    card["Skipped"] = int(len(df) - len(ran))
    return card


def save(df: pd.DataFrame, card: dict) -> None:
    OUT.mkdir(exist_ok=True)
    df.to_csv(OUT / "offline_results.csv", index=False)
    (OUT / "offline_baseline.json").write_text(json.dumps(card, indent=2))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--judge", action="store_true")
    ap.add_argument("--min-score", type=float, default=0.0, help="fail (exit 1) below this overall score")
    args = ap.parse_args()
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    df = run(use_judge=args.judge)
    card = scorecard(df)
    save(df, card)
    print("\nAGENT EVALUATION SCORECARD\n" + "-" * 40)
    for k, v in card.items():
        print(f"{k:22s}: {v}")
    return 1 if card["Overall"] < args.min_score else 0


if __name__ == "__main__":
    raise SystemExit(main())
