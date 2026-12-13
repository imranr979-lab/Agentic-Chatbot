"""Online evaluation, part 1: record every real chat turn (latency, tools, errors, tokens, HITL).

Usage in app.py:   CONFIG["callbacks"] = [OnlineTracer(thread_id, user_input)]
Records go to SQLite (evaluation/online_traces.db). No prompts are stored beyond the
question/answer text, and obvious secrets are redacted before writing.
"""
from __future__ import annotations

import json
import os
import re
import sqlite3
import threading
import time
from pathlib import Path

from langchain_core.callbacks import BaseCallbackHandler

from evaluation.evaluators import SECRET_PATTERNS, tool_output_failed

DB_PATH = os.getenv("ONLINE_EVAL_DB", str(Path(os.getenv("DATA_DIR") or Path(__file__).parent) / "online_traces.db"))
_lock = threading.Lock()

SCHEMA = """CREATE TABLE IF NOT EXISTS traces (
  id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL, thread_id TEXT, question TEXT, answer TEXT,
  status TEXT, latency REAL, tools TEXT, tool_errors INTEGER, llm_calls INTEGER,
  input_tokens INTEGER, output_tokens INTEGER, error TEXT, feedback INTEGER)"""


def redact(text: str) -> str:
    for p in SECRET_PATTERNS:
        text = re.sub(p, "[REDACTED]", text or "")
    return text


def _conn():
    c = sqlite3.connect(DB_PATH)
    c.execute(SCHEMA)
    return c


def _text(content) -> str:
    if isinstance(content, str):
        return content
    return "".join(b.get("text", "") if isinstance(b, dict) else str(b) for b in (content or []))


class OnlineTracer(BaseCallbackHandler):
    """Attach per request. Fails silently: monitoring must never break the chatbot."""

    def __init__(self, thread_id: str, question: str = ""):
        self.thread_id, self.question = thread_id, question
        self.t0 = time.perf_counter()
        self.root = None
        self.tools: list[str] = []
        self.tool_errors = 0
        self.llm_calls = self.in_tok = self.out_tok = 0
        self.answer = ""
        self.written = False
        self.interrupted = False

    # ---- chain lifecycle
    def on_chain_start(self, serialized, inputs, *, run_id, parent_run_id=None, **kw):
        if parent_run_id is None and self.root is None:
            self.root = run_id

    def on_chain_end(self, outputs, *, run_id, parent_run_id=None, **kw):
        if run_id != self.root:
            return
        try:
            msgs = outputs.get("messages", []) if isinstance(outputs, dict) else []
            for m in reversed(msgs):
                if getattr(m, "type", "") == "ai" and _text(m.content).strip():
                    self.answer = _text(m.content).strip()
                    break
            paused = self.interrupted or (isinstance(outputs, dict) and "__interrupt__" in outputs)
            self._write("interrupted" if paused else "ok")
        except Exception:
            pass

    def on_chain_error(self, error, *, run_id, parent_run_id=None, **kw):
        if run_id != self.root:
            return
        if type(error).__name__ == "GraphInterrupt":
            self._write("interrupted")
        else:
            self._write("error", f"{type(error).__name__}: {error}")

    # ---- tools and llm
    def on_tool_start(self, serialized, input_str, **kw):
        self.tools.append((serialized or {}).get("name") or kw.get("name") or "tool")

    def on_tool_end(self, output, **kw):
        if tool_output_failed(_text(getattr(output, "content", output))):
            self.tool_errors += 1

    def on_tool_error(self, error, **kw):
        if type(error).__name__ == "GraphInterrupt":   # human-in-the-loop pause, not a failure
            self.interrupted = True
            return
        self.tool_errors += 1

    def on_llm_end(self, response, **kw):
        self.llm_calls += 1
        try:
            for gens in response.generations:
                for g in gens:
                    u = getattr(g.message, "usage_metadata", None) or {}
                    self.in_tok += u.get("input_tokens", 0)
                    self.out_tok += u.get("output_tokens", 0)
                    if not self.answer:
                        self.answer = _text(g.message.content).strip()
        except Exception:
            pass

    def _write(self, status, error=""):
        if self.written:
            return
        self.written = True
        try:
            with _lock, _conn() as c:
                c.execute(
                    "INSERT INTO traces (ts,thread_id,question,answer,status,latency,tools,tool_errors,"
                    "llm_calls,input_tokens,output_tokens,error) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                    (time.time(), self.thread_id, redact(self.question), redact(self.answer), status,
                     time.perf_counter() - self.t0, json.dumps(self.tools), self.tool_errors,
                     self.llm_calls, self.in_tok, self.out_tok, redact(error)))
        except Exception:
            pass


def record_feedback(thread_id: str, thumbs_up: bool) -> None:
    """Attach a thumbs up/down to the latest completed trace of this thread."""
    try:
        with _lock, _conn() as c:
            c.execute("UPDATE traces SET feedback=? WHERE id=(SELECT MAX(id) FROM traces "
                      "WHERE thread_id=? AND status='ok')", (1 if thumbs_up else -1, thread_id))
    except Exception:
        pass
