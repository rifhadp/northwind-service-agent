"""Streamlit chat UI: model toggle, tool-call trace, and human-in-the-loop approval."""
import uuid
import streamlit as st
from langchain_core.messages import HumanMessage, AIMessage, ToolMessage
from app.graph import build_graph
from app.models import MODELS

st.set_page_config(page_title="Northwind Service Agent", page_icon="🛎️", layout="centered")

if "graph" not in st.session_state:
    st.session_state.graph = build_graph()
if "thread" not in st.session_state:
    st.session_state.thread = str(uuid.uuid4())
if "history" not in st.session_state:
    st.session_state.history = []  # list of ("user"|"assistant"|"trace", text)

st.title("Northwind Service Agent")
col1, col2 = st.columns([3, 2])
with col2:
    model_name = st.selectbox("Model", list(MODELS.keys()), index=0,
                              help="Same agent, two providers. Switch any time.")
st.caption("Multi-model agent · LangGraph · pgvector retrieval · human-approved refunds. Fictional data.")

cfg = {"configurable": {"thread_id": st.session_state.thread}}


def render_result(result):
    """Append new messages and tool traces from a graph result to history."""
    for m in result.get("messages", []):
        if isinstance(m, ToolMessage):
            st.session_state.history.append(("trace", f"🔧 {m.name} → {m.content[:400]}"))
        elif isinstance(m, AIMessage):
            for tc in (getattr(m, "tool_calls", None) or []):
                st.session_state.history.append(("trace", f"↳ calling {tc['name']}({tc['args']})"))
            if m.content:
                st.session_state.history.append(("assistant", m.content))


def run(payload):
    """Invoke the graph; detect an interrupt (pending refund approval)."""
    result = st.session_state.graph.invoke(payload, cfg)
    render_result(result)
    snap = st.session_state.graph.get_state(cfg)
    st.session_state.pending = bool(snap.next) and "approval" in snap.next


# replay history
for role, text in st.session_state.history:
    if role == "trace":
        st.caption(text)
    else:
        st.chat_message(role).write(text)

# pending approval banner
if st.session_state.get("pending"):
    st.warning("A refund is proposed and needs your approval before it is recorded.")
    a, b = st.columns(2)
    if a.button("Approve refund", type="primary"):
        run(None)  # resume past the interrupt -> tools run
        st.session_state.pending = False
        st.rerun()
    if b.button("Reject"):
        # drop the pending tool call by replacing the last message, then continue
        st.session_state.history.append(("assistant", "Refund rejected. Nothing was changed."))
        st.session_state.thread = str(uuid.uuid4())  # fresh thread; abandon the interrupted run
        st.session_state.pending = False
        st.rerun()

prompt = st.chat_input("Ask about an order, a product, or a refund…")
if prompt:
    st.session_state.history.append(("user", prompt))
    run({"messages": [HumanMessage(content=prompt)], "model_name": model_name})
    st.rerun()
