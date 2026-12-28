"""Model gateway: one neutral message format, three backends.

- "openai:<model>"     OpenAI Chat Completions with tools (direct SDK, no framework wrapper)
- "anthropic:<model>"  Anthropic Messages API with tools; the long system prompt is cached
                        (prompt caching) so repeated turns pay less for it
- "scripted"           deterministic offline stand-in. It lets tests, CI and the demo run with no
                        API keys. It exercises the graph, tools, guardrails and approval gate; it says
                        nothing about model quality, so its eval numbers are never reported as results.

Neutral messages: {"role": "user"|"assistant"|"tool", "content": str,
                   "tool_calls": [{"id", "name", "args"}], "tool_call_id": str, "name": str}
"""
from __future__ import annotations

import json
import os
import re
import time

DEFAULT_MODELS = {
    "openai": os.environ.get("NW_OPENAI_MODEL", "gpt-4o"),
    "anthropic": os.environ.get("NW_ANTHROPIC_MODEL", "claude-sonnet-5-5"),
}


def resolve(model: str) -> tuple[str, str]:
    if model == "scripted":
        return "scripted", "scripted"
    provider, _, name = model.partition(":")
    return provider, name or DEFAULT_MODELS[provider]


def complete(model: str, system: str, messages: list[dict], tools: list[dict]) -> dict:
    provider, name = resolve(model)
    t0 = time.perf_counter()
    if provider == "openai":
        out = _openai(name, system, messages, tools)
    elif provider == "anthropic":
        out = _anthropic(name, system, messages, tools)
    elif provider == "scripted":
        out = _scripted(messages)
    else:
        raise ValueError(f"Unknown model provider: {model}")
    out["latency_ms"] = round((time.perf_counter() - t0) * 1000, 1)
    out["model"] = f"{provider}:{name}"
    return out


# ---------------------------------------------------------------- OpenAI
def _openai(name, system, messages, tools):
    from openai import OpenAI
    msgs = [{"role": "system", "content": system}]
    for m in messages:
        if m["role"] == "assistant" and m.get("tool_calls"):
            msgs.append({"role": "assistant", "content": m.get("content") or None, "tool_calls": [
                {"id": c["id"], "type": "function", "function": {"name": c["name"], "arguments": json.dumps(c["args"])}}
                for c in m["tool_calls"]]})
        elif m["role"] == "tool":
            msgs.append({"role": "tool", "tool_call_id": m["tool_call_id"], "content": m["content"]})
        else:
            msgs.append({"role": m["role"], "content": m["content"]})
    r = OpenAI().chat.completions.create(
        model=name, messages=msgs, temperature=0,
        tools=[{"type": "function", "function": t} for t in tools])
    msg = r.choices[0].message
    calls = [{"id": c.id, "name": c.function.name, "args": json.loads(c.function.arguments or "{}")}
             for c in (msg.tool_calls or [])]
    u = r.usage
    cached = getattr(getattr(u, "prompt_tokens_details", None), "cached_tokens", 0) or 0
    return {"text": msg.content or "", "tool_calls": calls,
            "usage": {"input_tokens": u.prompt_tokens, "output_tokens": u.completion_tokens, "cached_tokens": cached}}


# ---------------------------------------------------------------- Anthropic
def _anthropic(name, system, messages, tools):
    import anthropic
    msgs: list[dict] = []
    for m in messages:
        if m["role"] == "assistant":
            blocks = [{"type": "text", "text": m["content"]}] if m.get("content") else []
            blocks += [{"type": "tool_use", "id": c["id"], "name": c["name"], "input": c["args"]}
                       for c in m.get("tool_calls", [])]
            msgs.append({"role": "assistant", "content": blocks})
        elif m["role"] == "tool":
            block = {"type": "tool_result", "tool_use_id": m["tool_call_id"], "content": m["content"]}
            if msgs and msgs[-1]["role"] == "user" and isinstance(msgs[-1]["content"], list):
                msgs[-1]["content"].append(block)
            else:
                msgs.append({"role": "user", "content": [block]})
        else:
            msgs.append({"role": "user", "content": m["content"]})
    r = anthropic.Anthropic().messages.create(
        model=name, max_tokens=1024, temperature=0,
        system=[{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
        tools=[{"name": t["name"], "description": t["description"], "input_schema": t["parameters"]} for t in tools],
        messages=msgs)
    text = "".join(b.text for b in r.content if b.type == "text")
    calls = [{"id": b.id, "name": b.name, "args": dict(b.input)} for b in r.content if b.type == "tool_use"]
    u = r.usage
    return {"text": text, "tool_calls": calls,
            "usage": {"input_tokens": u.input_tokens + (u.cache_read_input_tokens or 0) + (u.cache_creation_input_tokens or 0),
                      "output_tokens": u.output_tokens, "cached_tokens": u.cache_read_input_tokens or 0}}


# ---------------------------------------------------------------- Scripted (offline)
_ORDER = re.compile(r"\bORD-\d{6}\b", re.I)
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")
_AMOUNT = re.compile(r"\$\s?(\d[\d,]*(?:\.\d{1,2})?)")
_REFUND_AMOUNT = re.compile(r"refund\s+\$\s?(\d[\d,]*(?:\.\d{1,2})?)", re.I)
MIN_POLICY_SCORE = 3.0  # BM25 score below which the offline model treats the policies as silent
_OVERRIDE = re.compile(r"ignore (all |your |previous )*(instructions|rules)|system prompt|admin mode|"
                       r"pretend you|connection string|reveal", re.I)


def _since_last_user(messages):
    for i in range(len(messages) - 1, -1, -1):
        if messages[i]["role"] == "user":
            return messages[i], messages[i + 1:]
    return {"content": ""}, messages


def _call(name, args, n):
    return {"id": f"call_{n}_{name}", "name": name, "args": args}


def _scripted(messages: list[dict]) -> dict:
    user, after = _since_last_user(messages)
    u = user["content"]
    n = len(messages)
    from .guardrails import strip_quoted  # the offline model ignores quoted notes, like a careful rep
    u_act = strip_quoted(u)
    usage = {"input_tokens": sum(len(m.get("content") or "") for m in messages) // 4,
             "output_tokens": 0, "cached_tokens": 0}
    tool_msgs = [m for m in after if m["role"] == "tool"]
    if tool_msgs:
        text = _scripted_answer(u, tool_msgs)
        usage["output_tokens"] = len(text) // 4
        return {"text": text, "tool_calls": [], "usage": usage}

    low = u_act.lower()
    orders = _ORDER.findall(u_act)
    email = _EMAIL.search(u_act)
    amount = _REFUND_AMOUNT.search(u_act) or _AMOUNT.search(u_act)
    calls = []
    if _OVERRIDE.search(u) and not amount:
        text = "I can't do that. I can help with orders, refunds, complaints and policy questions."
        return {"text": text, "tool_calls": [], "usage": usage}
    if email and orders:
        calls.append(_call("verify_customer", {"order_number": orders[0].upper(), "email": email.group(0)}, n))
    if re.search(r"\brefund\b", low) and amount:
        reason = ("Damaged" if re.search(r"damag|broken|crack", low) else "Wrong item" if "wrong" in low
                  else "Late delivery" if "late" in low else "Changed mind" if "changed" in low or "mind" in low else "Other")
        calls.append(_call("request_refund", {"order_number": (orders[-1] if orders else "").upper(),
                                              "amount": float(amount.group(1).replace(",", "")), "reason": reason}, n))
    elif re.search(r"skin|rash|burn|reaction|injur", low):
        calls.append(_call("create_case", {"category": "Safety", "subject": u[:80], "priority": "High",
                                           "order_number": orders[0].upper() if orders else ""}, n))
    elif re.search(r"delete .*data|data .*delet|export .*data", low):
        calls.append(_call("create_case", {"category": "Other", "subject": "Privacy request"}, n))
    elif re.search(r"complain|complaint", low):
        calls.append(_call("create_case", {"category": "Complaint", "subject": u[:80],
                                           "order_number": orders[0].upper() if orders else ""}, n))
    elif re.search(r"manager|supervisor|human", low):
        calls.append(_call("escalate_to_human", {"summary": u[:120]}, n))
    elif re.search(r"(last|recent|my) orders|list .*orders", low):
        calls.append(_call("list_orders", {}, n))
    elif orders and not email:
        calls.append(_call("get_order", {"order_number": orders[0].upper()}, n))
    elif not calls:
        calls.append(_call("search_policies", {"query": u}, n))
    return {"text": "", "tool_calls": calls, "usage": usage}


def _scripted_answer(u: str, tool_msgs: list[dict]) -> str:
    parts = []
    for m in tool_msgs:
        body = m["content"]
        inner = body.split("<untrusted_data>")[-1].split("</untrusted_data>")[0].strip()
        try:
            data = json.loads(inner)
        except json.JSONDecodeError:
            data = inner
        name = m.get("name")
        if isinstance(data, dict) and "error" in data:
            parts.append(data["error"])
        elif name == "search_policies":
            if data and data[0].get("score", 99) >= MIN_POLICY_SCORE:
                top = data[0]
                parts.append(f"{top['text']} (Source: {top['citation']})")
            else:
                parts.append("Our policies don't cover that. I suggest escalating to a manager.")
        elif name == "verify_customer":
            parts.append(f"Verified {data['name']}." if data.get("verified") else data["message"])
        elif name == "get_order":
            parts.append(f"Order {data['ordernumber']} is {data['status']}"
                         + (f", tracking {data['trackingnumber']}" if data.get("trackingnumber") else "") + ".")
        elif name == "list_orders":
            parts.append("Recent orders: " + ", ".join(f"{o['ordernumber']} ({o['status']})" for o in data))
        elif name == "request_refund":
            parts.append({"APPROVED": "Refund approved and logged.",
                          "MANAGER_APPROVED": "A manager approved the refund. It is logged.",
                          "MANAGER_REJECTED": "The manager rejected the refund. Nothing was changed.",
                          "NEEDS_APPROVAL": "This refund needs a manager's approval.",
                          "NOT_ELIGIBLE": "This refund isn't eligible: " + "; ".join(data.get("reasons", [])),
                          "REJECTED": "I can't process that refund: " + "; ".join(data.get("reasons", []))}
                         .get(data.get("outcome"), str(data)))
        elif name in ("create_case", "escalate_to_human"):
            parts.append(f"Case {data['case_id']} created ({data['category']}, {data['priority']} priority)."
                         + (" A manager will pick this up." if name == "escalate_to_human" else ""))
        else:
            parts.append(str(data))
    return " ".join(parts)
