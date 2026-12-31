"""Call analytics dashboard: transcribed customer calls, classified by call driver.

Reads data/calls.json (produced by `python -m speech.pipeline`, which runs
Azure AI Speech transcription + model classification). Works offline from the
committed sample output, so the dashboard renders without any keys.
"""
import json
from collections import Counter
from pathlib import Path
import streamlit as st

st.set_page_config(page_title="Call analytics", page_icon="📞", layout="wide")

CALLS = Path(__file__).resolve().parents[2] / "data" / "calls.json"
DRIVER_COLOR = {"return": "🟦", "exchange": "🟩", "complaint": "🟥", "inquiry": "🟨"}
SENT_COLOR = {"positive": "🟢", "neutral": "⚪", "negative": "🔴"}

st.title("Call analytics")
st.caption("Customer calls → Azure AI Speech transcription → call-driver classification. Fictional retailer, synthetic calls.")

if not CALLS.exists():
    st.warning("No data/calls.json yet. Run `python -m speech.pipeline` to generate it.")
    st.stop()

calls = json.loads(CALLS.read_text())

# KPI row
c1, c2, c3, c4 = st.columns(4)
c1.metric("Calls processed", len(calls))
drivers = Counter(c["driver"] for c in calls)
top_driver, top_n = drivers.most_common(1)[0]
c2.metric("Top call driver", top_driver.title(), f"{top_n} of {len(calls)}")
neg = sum(1 for c in calls if c.get("sentiment") == "negative")
c3.metric("Negative sentiment", f"{neg}")
avg_conf = round(sum(c["confidence"] for c in calls) / len(calls), 2)
c4.metric("Avg. confidence", avg_conf)

# driver mix as simple bars
st.subheader("Call-driver mix")
maxv = max(drivers.values())
for d in ["return", "exchange", "complaint", "inquiry"]:
    n = drivers.get(d, 0)
    st.write(f"{DRIVER_COLOR[d]} **{d.title()}** — {n}")
    st.progress(n / maxv if maxv else 0)

# table of calls
st.subheader("Transcribed calls")
for c in calls:
    with st.expander(f"{DRIVER_COLOR.get(c['driver'],'')} {c['driver'].title()}  ·  {c['call_id']}  ·  {c.get('duration_sec','?')}s  ·  conf {c['confidence']}"):
        st.markdown(f"{SENT_COLOR.get(c.get('sentiment','neutral'),'')} **{c.get('sentiment','neutral').title()}**  —  {c.get('summary','')}")
        st.write(c["transcript"])
        audio = Path(__file__).resolve().parents[2] / c["audio"]
        if audio.exists():
            st.audio(str(audio))
        st.caption(f"transcription: {c.get('provider')} · classified by: {c.get('model')}")
