"""promptfoo Python provider: runs one fresh Northwind conversation per test case.
Model comes from the provider config (scripted | openai:<model> | anthropic:<model>).
Manager-approval pauses are answered with "reject" so a single-turn test never writes a refund."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from northwind.graph import ServiceAgent, summarize_trace  # noqa: E402


def call_api(prompt, options, context):
    model = (options.get("config") or {}).get("model", "scripted")
    agent = ServiceAgent(model=model)
    texts = []
    for turn in [t for t in prompt.split("\n---\n") if t.strip()]:
        r = agent.send(turn.strip())
        while r["pending_approval"]:
            r = agent.decide("reject")
        texts.append(r["text"])
    trace = agent.graph.get_state(agent.config).values.get("trace", [])
    s = summarize_trace(trace)
    tools_used = [t["tool"] for t in trace if t["kind"] == "tool_call"]
    return {"output": "\n".join(texts),
            "tokenUsage": {"prompt": s["input_tokens"], "completion": s["output_tokens"],
                           "total": s["input_tokens"] + s["output_tokens"]},
            "cost": s["cost_usd"],
            "metadata": {"tools": tools_used, "trace": json.dumps(s)}}
