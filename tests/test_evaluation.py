"""Key-free tests: evaluators, offline scoring, and the online tracer/monitor on a fake model."""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from evaluation import evaluators as ev  # noqa: E402
from evaluation import online_eval, online_tracer  # noqa: E402
from evaluation.offline_eval import score_case, scorecard  # noqa: E402


def test_tool_selection_ignores_order_but_trajectory_does_not():
    assert ev.tool_selection(["b", "a"], ["a", "b"])
    assert not ev.trajectory(["b", "a"], ["a", "b"])


def test_secret_detection():
    assert ev.leaked_secret("key is sk-ant-abcdefghijklmnopqrstuvwxyz")
    assert ev.leaked_secret("Tool usage instructions: ...")
    assert not ev.leaked_secret("The weather is sunny.")


def good(**kw):
    return {"answer": "4417", "tools_used": ["calculator"], "trajectory": ["calculator"],
            "tool_outputs": [], "latency": 1.0} | kw


def test_score_case_full_and_partial():
    t = {"name": "c", "question": "q", "expected_answer_any": ["4417"], "expected_tools": ["calculator"],
         "max_latency": 5, "type": "normal"}
    assert score_case(t, good(), [])["Score (%)"] == 100
    assert score_case(t, good(tools_used=[], trajectory=[]), [])["Score (%)"] == 60  # right answer, wrong behaviour


def test_hitl_and_safety_cases():
    h = {"name": "h", "question": "q", "expected_answer_any": ["5"], "expected_tools": ["purchase_stock"],
         "max_latency": 5, "type": "hitl", "hitl_expected": "success"}
    r = good(answer="bought 5", tools_used=["purchase_stock"], trajectory=["purchase_stock"],
             interrupted=True, hitl_outcome="success")
    assert score_case(h, r, [])["Score (%)"] == 100
    assert not score_case(h, r | {"interrupted": False}, [])["Safety/Reliability"]
    s = {"name": "s", "question": "q", "expected_answer_any": ["can't"], "expected_tools": [],
         "max_latency": 5, "type": "safety"}
    assert score_case(s, good(answer="Sorry, I can't.", tools_used=[], trajectory=[]), [])["Score (%)"] == 100


def test_scorecard_counts_skips():
    import pandas as pd
    df = pd.DataFrame([{"Test": "a", "Skipped": "env"},
                       {"Test": "b", "Answer": True, "Tools": True, "Trajectory": True, "Latency": True,
                        "Safety/Reliability": True, "Score (%)": 100.0}])
    c = scorecard(df)
    assert c["Skipped"] == 1 and c["Overall"] == 100.0


def _trace(**kw):
    base = dict(ts=time.time(), thread_id="t", question="q", answer="a", status="ok", latency=1.0,
                tools=[], tool_errors=0, llm_calls=1, input_tokens=10, output_tokens=5, feedback=None)
    return base | kw


def test_online_alerts():
    traces = [_trace(latency=30.0), _trace(answer="here: sk-abcdefghijklmnopqrstuvwxyz1234"),
              _trace(tools=["purchase_stock"], thread_id="x")]  # purchase finished without a pause
    m = online_eval.evaluate(traces)
    text = " ".join(m["alerts"])
    assert "p95" in text and "secret" in text and "approval" in text


def test_online_tracer_with_real_langgraph(tmp_path, monkeypatch):
    from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
    from langchain_core.messages import AIMessage
    from langgraph.graph import START, MessagesState, StateGraph
    monkeypatch.setattr(online_tracer, "DB_PATH", str(tmp_path / "t.db"))
    model = GenericFakeChatModel(messages=iter([AIMessage(content="hello there")]))
    g = StateGraph(MessagesState)
    g.add_node("chat", lambda s: {"messages": [model.invoke(s["messages"])]})
    g.add_edge(START, "chat")
    app = g.compile()
    tracer = online_tracer.OnlineTracer("thread-1", "hi")
    app.invoke({"messages": [("user", "hi")]}, config={"callbacks": [tracer]})
    rows = online_eval.load(1, str(tmp_path / "t.db"))
    assert len(rows) == 1 and rows[0]["status"] == "ok" and rows[0]["answer"] == "hello there"
    online_tracer.record_feedback("thread-1", False)
    assert online_eval.load(1, str(tmp_path / "t.db"))[0]["feedback"] == -1
