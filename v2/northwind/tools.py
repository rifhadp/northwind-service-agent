"""Agent tools. Each tool has a JSON schema (shared by the OpenAI and Anthropic adapters) and a
Python implementation that runs against the conversation's database.

Read tools run immediately. Write tools are tiered:
- create_case, escalate_to_human: low-risk writes, run when the action gate allows them.
- request_refund: never writes directly. The policy engine decides APPROVED / NEEDS_APPROVAL /
  NOT_ELIGIBLE / REJECTED. NEEDS_APPROVAL pauses the graph for a manager (LangGraph interrupt).
"""
from __future__ import annotations

import sqlite3

from . import policy, retrieval
from .store import next_id

SCHEMAS = [
    {"name": "search_policies",
     "description": "Search Northwind service policies. Use for any policy, limit, window or process question. Returns sections with citations.",
     "parameters": {"type": "object", "properties": {"query": {"type": "string"}}, "required": ["query"]}},
    {"name": "verify_customer",
     "description": "Verify the customer with two factors: an order number and the email on file. Required before showing any order or customer data.",
     "parameters": {"type": "object", "properties": {"order_number": {"type": "string"}, "email": {"type": "string"}},
                    "required": ["order_number", "email"]}},
    {"name": "get_order",
     "description": "Get status, tracking, dates, total and line items for one order of the verified customer.",
     "parameters": {"type": "object", "properties": {"order_number": {"type": "string"}}, "required": ["order_number"]}},
    {"name": "list_orders",
     "description": "List the verified customer's 10 most recent orders, newest first.",
     "parameters": {"type": "object", "properties": {}}},
    {"name": "request_refund",
     "description": "Request a refund on an order of the verified customer. The policy engine decides; amounts over the representative limit go to a manager for approval.",
     "parameters": {"type": "object", "properties": {"order_number": {"type": "string"}, "amount": {"type": "number"},
                    "reason": {"type": "string", "enum": ["Damaged", "Wrong item", "Late delivery", "Changed mind", "Other"]}},
                    "required": ["order_number", "amount", "reason"]}},
    {"name": "create_case",
     "description": "Create a service case. Use category Complaint for complaints, Safety with priority High for injuries or reactions, Other with subject 'Privacy request' for data deletion or export.",
     "parameters": {"type": "object", "properties": {"category": {"type": "string", "enum": ["Complaint", "Safety", "Refund", "Other"]},
                    "subject": {"type": "string"}, "priority": {"type": "string", "enum": ["Normal", "High"]},
                    "order_number": {"type": "string"}}, "required": ["category", "subject"]}},
    {"name": "escalate_to_human",
     "description": "Hand the conversation to a human manager with a short summary.",
     "parameters": {"type": "object", "properties": {"summary": {"type": "string"}}, "required": ["summary"]}},
]
NAMES = {s["name"] for s in SCHEMAS}


class ToolError(Exception):
    pass


def _require_verified(session: dict) -> str:
    cust = session.get("verified_customer")
    if not cust:
        raise ToolError("Customer is not verified. Ask for the order number and the email on file, then call verify_customer.")
    return cust


def _owned_order(conn, session, order_number):
    cust = _require_verified(session)
    row = conn.execute("SELECT * FROM orders WHERE ordernumber=?", (order_number.strip().upper(),)).fetchone()
    if row is None:
        raise ToolError(f"Order {order_number} not found.")
    if row["customernumber"] != cust:
        raise ToolError("That order does not belong to the verified customer. Do not share it.")
    return row


def run(name: str, args: dict, conn: sqlite3.Connection, session: dict):
    if name not in NAMES:
        raise ToolError(f"Unknown tool {name}")
    return globals()[f"_t_{name}"](conn, session, **args)


def _t_search_policies(conn, session, query: str):
    return [{"citation": h["citation"], "text": h["content"], "score": h["score"]} for h in retrieval.search(query, k=3)]


def _t_verify_customer(conn, session, order_number: str, email: str):
    row = conn.execute(
        "SELECT c.customernumber, c.fullname, c.loyaltytier FROM orders o JOIN customers c "
        "ON o.customernumber=c.customernumber WHERE o.ordernumber=? AND lower(c.email)=lower(?)",
        (order_number.strip().upper(), email.strip())).fetchone()
    if row is None:
        return {"verified": False, "message": "The order number and email do not match our records."}
    session["verified_customer"] = row["customernumber"]
    return {"verified": True, "customer_number": row["customernumber"], "name": row["fullname"],
            "loyalty_tier": row["loyaltytier"]}


def _t_get_order(conn, session, order_number: str):
    o = _owned_order(conn, session, order_number)
    lines = conn.execute("SELECT productname, quantity, unitprice, finalsale FROM orderlines WHERE ordernumber=?",
                         (o["ordernumber"],)).fetchall()
    return {**{k: o[k] for k in o.keys()}, "lines": [dict(l) for l in lines]}


def _t_list_orders(conn, session):
    cust = _require_verified(session)
    rows = conn.execute("SELECT ordernumber, orderdate, status, total FROM orders WHERE customernumber=? "
                        "ORDER BY orderdate DESC LIMIT 10", (cust,)).fetchall()
    return [dict(r) for r in rows]


def _t_request_refund(conn, session, order_number: str, amount: float, reason: str):
    o = _owned_order(conn, session, order_number)
    d = policy.decide_refund(conn, o["ordernumber"], float(amount), reason)
    return {"order_number": o["ordernumber"], "amount": float(amount), "reason": reason, **d.as_dict()}


def _t_create_case(conn, session, category: str, subject: str, priority: str = "Normal", order_number: str = ""):
    if category == "Safety":
        priority = "High"
    cid = next_id(conn, "cases", "caseid", "CAS-")
    conn.execute("INSERT INTO cases (caseid, ordernumber, customernumber, category, sentiment, createdon, "
                 "createdbyagent, conversationid, subject, priority) VALUES (?,?,?,?,?,?,?,?,?,?)",
                 (cid, order_number or "", session.get("verified_customer") or "", category, "Neutral",
                  policy.today().isoformat(), 1, session.get("conversation_id", ""), subject, priority))
    conn.commit()
    return {"case_id": cid, "category": category, "priority": priority}


def _t_escalate_to_human(conn, session, summary: str):
    res = _t_create_case(conn, session, "Other", f"Escalation: {summary[:120]}", "Normal")
    session["escalated"] = True
    return {"handoff": "queued for a service manager", **res}


def apply_refund(conn: sqlite3.Connection, session: dict, request: dict, approved_by: str) -> dict:
    """Write the refund after the policy engine (and, if needed, a manager) approved it."""
    rid = next_id(conn, "refunds", "refundid", "RFD-")
    status = "Approved"
    conn.execute("INSERT INTO refunds (refundid, ordernumber, caseid, amount, reason, status, needsapproval, createdon) "
                 "VALUES (?,?,?,?,?,?,?,?)",
                 (rid, request["order_number"], "", request["amount"], request["reason"], status,
                  1 if approved_by == "manager" else 0, policy.today().isoformat()))
    conn.commit()
    return {"refund_id": rid, "status": status, "approved_by": approved_by, "amount": request["amount"]}
