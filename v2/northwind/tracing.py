"""Per-call telemetry: tokens, cache hits, latency, tool calls and (optionally) dollars.

Always: a structured record per model call and tool call, kept on the conversation and written to
NW_TRACE_FILE (JSONL) when set. PII is redacted before anything is written.

Optional: OpenTelemetry spans using the GenAI semantic conventions (chat / execute_tool, with
gen_ai.usage.input_tokens, gen_ai.usage.output_tokens, gen_ai.conversation.id, gen_ai.tool.name).
Enabled when the opentelemetry SDK is installed and OTEL_EXPORTER_OTLP_ENDPOINT is set (for example
a self-hosted Langfuse OTLP endpoint). The conventions are still marked "Development" upstream.

Cost: set NW_PRICES to a JSON file like pricing.example.json with *current* per-million-token prices
for the models you run. No prices are hard-coded, so no stale numbers end up in a results table.
"""
from __future__ import annotations

import json
import os
import time
from contextlib import contextmanager

from .guardrails import redact

_PRICES = None
_TRACER = None


def prices() -> dict:
    global _PRICES
    if _PRICES is None:
        path = os.environ.get("NW_PRICES")
        _PRICES = json.load(open(path)) if path and os.path.exists(path) else {}
    return _PRICES


def cost_usd(model: str, usage: dict) -> float | None:
    p = prices().get(model)
    if not p or not (p.get("input") or p.get("output")):
        return None  # unknown or unfilled price: report nothing rather than $0
    cached = usage.get("cached_tokens", 0)
    fresh = usage.get("input_tokens", 0) - cached
    return round((fresh * p["input"] + cached * p.get("cached_input", p["input"]) +
                  usage.get("output_tokens", 0) * p["output"]) / 1e6, 6)


def _tracer():
    global _TRACER
    if _TRACER is None and os.environ.get("OTEL_EXPORTER_OTLP_ENDPOINT"):
        try:
            from opentelemetry import trace
            from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
            from opentelemetry.sdk.resources import Resource
            from opentelemetry.sdk.trace import TracerProvider
            from opentelemetry.sdk.trace.export import BatchSpanProcessor
            provider = TracerProvider(resource=Resource.create({"service.name": "northwind-service-agent"}))
            provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter()))
            trace.set_tracer_provider(provider)
            _TRACER = trace.get_tracer("northwind")
        except ImportError:
            _TRACER = False
    return _TRACER or None


@contextmanager
def span(name: str, attrs: dict):
    t = _tracer()
    if t is None:
        yield None
        return
    with t.start_as_current_span(name, attributes={k: v for k, v in attrs.items() if v is not None}) as s:
        yield s


def record(kind: str, conversation_id: str, **fields) -> dict:
    rec = {"ts": round(time.time(), 3), "kind": kind, "conversation_id": conversation_id, **fields}
    path = os.environ.get("NW_TRACE_FILE")
    if path:
        with open(path, "a", encoding="utf-8") as f:
            f.write(redact(json.dumps(rec, default=str)) + "\n")
    return rec
