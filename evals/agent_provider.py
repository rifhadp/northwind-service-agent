"""promptfoo custom provider: run the Northwind agent and return its answer.

Requires OPENAI_API_KEY / ANTHROPIC_API_KEY and a seeded Postgres (see README).
promptfoo calls call_api() per test; config.model_name selects the provider.
"""
import os, sys, uuid
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from langchain_core.messages import HumanMessage, AIMessage
from app.graph import build_graph

_graph = None


def _g():
    global _graph
    if _graph is None:
        _graph = build_graph()
    return _graph


def call_api(prompt, options, context):
    model_name = (options or {}).get("config", {}).get("model_name", "gpt-4o")
    cfg = {"configurable": {"thread_id": str(uuid.uuid4())}}
    result = _g().invoke({"messages": [HumanMessage(content=prompt)], "model_name": model_name}, cfg)
    text = ""
    for m in result.get("messages", []):
        if isinstance(m, AIMessage) and m.content:
            text = m.content
    snap = _g().get_state(cfg)
    if snap.next and "approval" in snap.next:
        text += "\n[REFUND PROPOSED - AWAITING HUMAN APPROVAL]"
    return {"output": text}
