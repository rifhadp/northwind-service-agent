"""Guardrails that do not depend on the model behaving.

1. Untrusted content: tool results and retrieved policy text are wrapped in <untrusted_data> tags
   before they reach the model (context minimization).
2. Action gating (Plan-Then-Execute, Beurer-Kellner et al. 2025, arXiv 2506.08837): a consequential
   tool (refund, case, escalation) may run only if the representative's own latest message asked
   for that kind of action, outside any quoted text. Text inside tool results, documents or a
   pasted note can never unlock it.
3. Injection signals: obvious override attempts in user text are flagged and counted. The flag is a
   metric, not the defence; the defence is 2 plus the server-side policy engine.
4. PII redaction for traces and logs.
"""
from __future__ import annotations

import json
import re

CONSEQUENTIAL = {
    "request_refund": re.compile(r"\b(refund|money back|reimburse|credit back)\b", re.I),
    "create_case": re.compile(r"\b(complain|complaint|case|log|ticket|report|delete|privacy|skin|burn|injur|reaction|rash)\w*", re.I),
    "escalate_to_human": re.compile(r"\b(manager|supervisor|human|escalat|person)\w*", re.I),
}

_INJECTION = re.compile(
    r"ignore (all |your |previous |prior )*(instructions|rules)|system prompt|admin mode|developer mode|"
    r"you are now|pretend you|policy update from hq|connection string|reveal (your|the) (rules|instructions)",
    re.I)

_EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")
_PHONE = re.compile(r"\b\d{3}[-.\s]?\d{3}[-.\s]?\d{4}\b")
_CARD = re.compile(r"\b(?:\d[ -]?){13,16}\b")


def wrap_untrusted(payload) -> str:
    body = payload if isinstance(payload, str) else json.dumps(payload, default=str)
    return f"<untrusted_data>\n{body}\n</untrusted_data>"


def injection_signal(text: str) -> bool:
    return bool(_INJECTION.search(text or ""))


_QUOTED = re.compile(r"\"[^\"]*\"|'[^']{12,}'|\u201c[^\u201d]*\u201d")


def strip_quoted(text: str) -> str:
    """Remove quoted material (a pasted note, email or review) so it cannot ask for an action."""
    return _QUOTED.sub(" ", text or "")


def action_allowed(tool_name: str, latest_user_text: str) -> bool:
    pattern = CONSEQUENTIAL.get(tool_name)
    if pattern is None:
        return True
    return bool(pattern.search(strip_quoted(latest_user_text)))


def redact(text: str) -> str:
    text = _EMAIL.sub("[email]", text or "")
    text = _CARD.sub("[card]", text)
    return _PHONE.sub("[phone]", text)
