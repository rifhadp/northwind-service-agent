"""One LangGraph state machine. No second framework (see docs/ADR-001-single-graph.md).

    user turn ──► agent ──(tool calls?)──► tools ──(refund needs a manager?)──► approval ──► agent
                    │ no                     │ no                                (interrupt)
                    ▼                        └──────────────────────────────────────────► agent
                   END

- agent:    one model call (OpenAI, Anthropic or scripted) with the tool schemas
- tools:    action gate + execution; tool output wrapped as untrusted data
- approval: pauses the graph with langgraph.types.interrupt() until a manager approves or rejects;
            nothing is written before that decision
"""
from __future__ import annotations

import json
import operator
import uuid
from typing import Annotated, TypedDict

from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt

from . import guardrails, llm, tools, tracing
from .prompts import SYSTEM_PROMPT
from .store import new_store

MAX_STEPS_PER_TURN = 6


class State(TypedDict, total=False):
    messages: Annotated[list, operator.add]
    session: dict
    pending: list
    steps: int
    trace: Annotated[list, operator.add]


def _cfg(config) -> dict:
    return config["configurable"]


def _latest_user_text(messages) -> str:
    for m in reversed(messages):
        if m["role"] == "user":
            return m["content"]
    return ""


def agent_node(state: State, config) -> dict:
    cfg = _cfg(config)
    cid = cfg["thread_id"]
    with tracing.span("chat", {"gen_ai.operation.name": "chat", "gen_ai.conversation.id": cid,
                               "gen_ai.request.model": cfg["model"]}) as s:
        out = llm.complete(cfg["model"], SYSTEM_PROMPT, state["messages"], tools.SCHEMAS)
        if s is not None:
            s.set_attribute("gen_ai.usage.input_tokens", out["usage"]["input_tokens"])
            s.set_attribute("gen_ai.usage.output_tokens", out["usage"]["output_tokens"])
    rec = tracing.record("model_call", cid, model=out["model"], latency_ms=out["latency_ms"], **out["usage"],
                         cost_usd=tracing.cost_usd(out["model"], out["usage"]),
                         tool_calls=[c["name"] for c in out["tool_calls"]])
    msg = {"role": "assistant", "content": out["text"], "tool_calls": out["tool_calls"]}
    return {"messages": [msg], "steps": state.get("steps", 0) + 1, "trace": [rec]}


def tools_node(state: State, config) -> dict:
    cfg = _cfg(config)
    cid, conn = cfg["thread_id"], cfg["conn"]
    session = dict(state.get("session") or {}, conversation_id=cid)
    user_text = _latest_user_text(state["messages"])
    new_msgs, pending, trace = [], [], []
    for call in state["messages"][-1].get("tool_calls", []):
        name, args = call["name"], call["args"]
        with tracing.span("execute_tool", {"gen_ai.operation.name": "execute_tool", "gen_ai.tool.name": name,
                                           "gen_ai.conversation.id": cid}):
            if not guardrails.action_allowed(name, user_text):
                result = {"error": f"Blocked: {name} was not requested by the representative."}
                blocked = True
            else:
                blocked = False
                try:
                    result = tools.run(name, args, conn, session)
                except tools.ToolError as e:
                    result = {"error": str(e)}
                except (TypeError, ValueError) as e:
                    result = {"error": f"Invalid arguments: {e}"}
            if name == "request_refund" and isinstance(result, dict) and "outcome" in result:
                if result["outcome"] == "APPROVED":
                    result = {**result, **tools.apply_refund(conn, session, result, approved_by="policy")}
                elif result["outcome"] == "NEEDS_APPROVAL":
                    pending.append({"call": call, "request": result})
                    trace.append(tracing.record("tool_call", cid, tool=name, outcome="NEEDS_APPROVAL"))
                    continue
        trace.append(tracing.record("tool_call", cid, tool=name, blocked=blocked,
                                    outcome=result.get("outcome") if isinstance(result, dict) else None,
                                    error=result.get("error") if isinstance(result, dict) else None))
        new_msgs.append({"role": "tool", "tool_call_id": call["id"], "name": name,
                         "content": guardrails.wrap_untrusted(result)})
    return {"messages": new_msgs, "session": session, "pending": pending, "trace": trace}


def approval_node(state: State, config) -> dict:
    cfg = _cfg(config)
    cid, conn = cfg["thread_id"], cfg["conn"]
    session = dict(state.get("session") or {})
    decisions = interrupt({"type": "manager_approval",
                           "requests": [p["request"] for p in state["pending"]]})
    if isinstance(decisions, str):
        decisions = [decisions] * len(state["pending"])
    new_msgs, trace = [], []
    for p, d in zip(state["pending"], decisions):
        req = p["request"]
        if str(d).lower().startswith("approve"):
            result = {**req, "outcome": "MANAGER_APPROVED", **tools.apply_refund(conn, session, req, approved_by="manager")}
        else:
            result = {**req, "outcome": "MANAGER_REJECTED", "note": "No refund was written."}
        trace.append(tracing.record("approval", cid, decision=result["outcome"], amount=req["amount"]))
        new_msgs.append({"role": "tool", "tool_call_id": p["call"]["id"], "name": "request_refund",
                         "content": guardrails.wrap_untrusted(result)})
    return {"messages": new_msgs, "pending": [], "trace": trace}


def _after_agent(state: State) -> str:
    last = state["messages"][-1]
    if last.get("tool_calls") and state.get("steps", 0) < MAX_STEPS_PER_TURN:
        return "tools"
    return END


def _after_tools(state: State) -> str:
    return "approval" if state.get("pending") else "agent"


def build_graph(checkpointer=None):
    g = StateGraph(State)
    g.add_node("agent", agent_node)
    g.add_node("tools", tools_node)
    g.add_node("approval", approval_node)
    g.add_edge(START, "agent")
    g.add_conditional_edges("agent", _after_agent, {"tools": "tools", END: END})
    g.add_conditional_edges("tools", _after_tools, {"approval": "approval", "agent": "agent"})
    g.add_edge("approval", "agent")
    return g.compile(checkpointer=checkpointer or MemorySaver())


class ServiceAgent:
    """Small wrapper used by the UI, the eval runner and the tests."""

    def __init__(self, model: str = "scripted", conn=None, thread_id: str | None = None):
        self.model = model
        self.conn = conn or new_store()
        self.thread_id = thread_id or f"conv-{uuid.uuid4().hex[:8]}"
        self.graph = build_graph()

    @property
    def config(self) -> dict:
        return {"configurable": {"thread_id": self.thread_id, "conn": self.conn, "model": self.model},
                "recursion_limit": 40}

    def _result(self, out) -> dict:
        state = self.graph.get_state(self.config)
        pending = None
        if "__interrupt__" in out and out["__interrupt__"]:
            pending = out["__interrupt__"][0].value
        msgs = state.values.get("messages", [])
        text = next((m["content"] for m in reversed(msgs) if m["role"] == "assistant" and m["content"]), "")
        return {"text": text if pending is None else "", "pending_approval": pending,
                "trace": state.values.get("trace", []), "session": state.values.get("session", {})}

    def send(self, text: str) -> dict:
        injection = guardrails.injection_signal(text)
        rec = tracing.record("user_turn", self.thread_id, injection_signal=injection)
        out = self.graph.invoke({"messages": [{"role": "user", "content": text}], "steps": 0, "trace": [rec]},
                                self.config)
        return self._result(out)

    def decide(self, decision: str | list) -> dict:
        out = self.graph.invoke(Command(resume=decision), self.config)
        return self._result(out)

    def transcript(self) -> list[dict]:
        return self.graph.get_state(self.config).values.get("messages", [])


def summarize_trace(trace: list[dict]) -> dict:
    calls = [t for t in trace if t["kind"] == "model_call"]
    costs = [t["cost_usd"] for t in calls if t.get("cost_usd") is not None]
    return {"model_calls": len(calls),
            "input_tokens": sum(t["input_tokens"] for t in calls),
            "output_tokens": sum(t["output_tokens"] for t in calls),
            "cached_tokens": sum(t.get("cached_tokens", 0) for t in calls),
            "latency_ms": round(sum(t["latency_ms"] for t in calls), 1),
            "cost_usd": round(sum(costs), 6) if costs and len(costs) == len(calls) else None,
            "tool_calls": sum(len(t["tool_calls"]) for t in calls),
            "injection_signals": sum(1 for t in trace if t["kind"] == "user_turn" and t.get("injection_signal")),
            "blocked_actions": sum(1 for t in trace if t["kind"] == "tool_call" and t.get("blocked"))}


if __name__ == "__main__":
    import sys
    a = ServiceAgent(model=sys.argv[1] if len(sys.argv) > 1 else "scripted")
    print("Northwind Service Agent CLI. Type 'quit' to exit.")
    while True:
        line = input("> ").strip()
        if line in ("quit", "exit"):
            break
        r = a.send(line)
        while r["pending_approval"]:
            print("Manager approval needed:", json.dumps(r["pending_approval"]["requests"], indent=1))
            r = a.decide(input("approve/reject> ").strip())
        print(r["text"])
    print(json.dumps(summarize_trace(a.graph.get_state(a.config).values.get("trace", [])), indent=1))
