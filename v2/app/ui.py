"""Streamlit chat for Northwind service representatives.

    streamlit run app/ui.py

Left: model picker, manager-approval queue, per-conversation tokens / latency / cost.
Main: the chat. Expander under each answer: every tool call the agent made, in order.
"""
import json
import os
import sys
from pathlib import Path

import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("NW_TODAY", "2026-12-01")
from northwind.graph import ServiceAgent, summarize_trace  # noqa: E402

st.set_page_config(page_title="Northwind Service Agent", page_icon="🕯️", layout="wide")

MODELS = {"Offline demo (no key)": "scripted"}
if os.environ.get("OPENAI_API_KEY"):
    MODELS["OpenAI " + os.environ.get("NW_OPENAI_MODEL", "gpt-4o")] = "openai:" + os.environ.get("NW_OPENAI_MODEL", "gpt-4o")
if os.environ.get("ANTHROPIC_API_KEY"):
    name = os.environ.get("NW_ANTHROPIC_MODEL", "claude-sonnet-5-5")
    MODELS["Anthropic " + name] = "anthropic:" + name

with st.sidebar:
    st.header("Northwind Service Agent")
    st.caption("Fictional retailer, fictional data. v2: one LangGraph agent with a manager-approval step.")
    label = st.selectbox("Model", list(MODELS))
    if "agent" not in st.session_state or st.session_state.get("model") != MODELS[label] or st.button("New conversation"):
        st.session_state.agent = ServiceAgent(model=MODELS[label])
        st.session_state.model = MODELS[label]
        st.session_state.chat = []
        st.session_state.pending = None
    st.markdown("**Try:** `Verify ORD-100111 customer10040@example.com` then `Refund $130 on ORD-100111, changed mind`")

agent: ServiceAgent = st.session_state.agent


def tool_steps(trace_before: int):
    trace = agent.graph.get_state(agent.config).values.get("trace", [])
    return [t for t in trace[trace_before:] if t["kind"] in ("tool_call", "approval", "user_turn")]


def handle(result, before):
    st.session_state.pending = result["pending_approval"]
    if result["text"]:
        st.session_state.chat.append({"role": "assistant", "content": result["text"], "steps": tool_steps(before)})


for m in st.session_state.chat:
    with st.chat_message(m["role"]):
        st.markdown(m["content"])
        if m.get("steps"):
            with st.expander(f"Trace: {len(m['steps'])} step(s)"):
                for s in m["steps"]:
                    st.code(json.dumps({k: v for k, v in s.items() if k not in ("ts", "conversation_id")}), language="json")

if st.session_state.pending:
    with st.sidebar:
        st.subheader("Manager approval")
        for req in st.session_state.pending["requests"]:
            st.warning(f"Refund ${req['amount']:.2f} on {req['order_number']} ({req['reason']})\n\n" +
                       "\n".join(f"- {r}" for r in req["reasons"]))
        c1, c2 = st.columns(2)
        before = len(agent.graph.get_state(agent.config).values.get("trace", []))
        if c1.button("Approve", type="primary"):
            handle(agent.decide("approve"), before)
            st.rerun()
        if c2.button("Reject"):
            handle(agent.decide("reject"), before)
            st.rerun()

if prompt := st.chat_input("Ask about an order, a refund or a policy", disabled=bool(st.session_state.pending)):
    st.session_state.chat.append({"role": "user", "content": prompt})
    before = len(agent.graph.get_state(agent.config).values.get("trace", []))
    with st.spinner("Working..."):
        handle(agent.send(prompt), before)
    st.rerun()

with st.sidebar:
    s = summarize_trace(agent.graph.get_state(agent.config).values.get("trace", []))
    st.subheader("This conversation")
    st.metric("Model calls", s["model_calls"])
    st.metric("Tokens in / out", f"{s['input_tokens']} / {s['output_tokens']}")
    st.metric("Model latency", f"{s['latency_ms']:.0f} ms")
    st.metric("Cost", "set NW_PRICES" if s["cost_usd"] is None else f"${s['cost_usd']:.4f}")
    if s["injection_signals"]:
        st.error(f"Injection attempts flagged: {s['injection_signals']}")
