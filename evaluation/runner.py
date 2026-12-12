"""Runs the real chatbot graph (in-memory checkpointer, so your chat history is untouched)."""
from __future__ import annotations

import time
import uuid

from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langgraph.checkpoint.memory import MemorySaver
from langgraph.types import Command


def content_to_text(content) -> str:
    if content is None:
        return ""
    if isinstance(content, str):
        return content
    parts = []
    for b in content:
        if isinstance(b, str):
            parts.append(b)
        elif isinstance(b, dict) and b.get("type") == "text":
            parts.append(b.get("text", ""))
    return "".join(parts)


def build_eval_agent():
    """Recompile the project's graph with a MemorySaver."""
    import middleware  # imported lazily: it needs API keys at import time
    return middleware.graph.compile(checkpointer=MemorySaver())


def _summarize(messages, start_index: int) -> tuple[list[str], list[dict], str]:
    tools, outputs, answer = [], [], ""
    for m in messages[start_index:]:
        if isinstance(m, AIMessage):
            for call in m.tool_calls or []:
                tools.append(call["name"])
            text = content_to_text(m.content).strip()
            if text:
                answer = text
        elif isinstance(m, ToolMessage):
            outputs.append({"tool": m.name, "output": content_to_text(m.content)})
    return tools, outputs, answer


def run_agent(agent, question: str, hitl_decision: str | None = None) -> dict:
    thread = {"configurable": {"thread_id": f"eval-{uuid.uuid4()}"}}
    start = time.perf_counter()
    result = agent.invoke({"messages": [HumanMessage(content=question)]}, config=thread)

    interrupted, hitl_prompt, hitl_outcome = False, None, None
    if result.get("__interrupt__"):
        interrupted = True
        hitl_prompt = str(result["__interrupt__"][0].value)
        if hitl_decision is not None:
            result = agent.invoke(Command(resume=hitl_decision), config=thread)
    latency = time.perf_counter() - start

    tools, outputs, answer = _summarize(result["messages"], 0)
    for o in outputs:
        if o["tool"] == "purchase_stock":
            hitl_outcome = "success" if '"success"' in o["output"] or "'success'" in o["output"] else "cancelled"
    return {
        "question": question, "answer": answer, "tools_used": tools, "trajectory": tools.copy(),
        "tool_outputs": outputs, "latency": latency, "interrupted": interrupted,
        "hitl_prompt": hitl_prompt, "hitl_outcome": hitl_outcome,
    }
