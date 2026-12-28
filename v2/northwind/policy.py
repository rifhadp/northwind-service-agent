"""Server-side policy engine for refunds.

The model never decides whether a refund is allowed. It can only *request* one; this module
applies Returns and refunds policy v3.2 (policies/returns-and-refunds.md) and returns a decision.
Thresholds live here, not in the prompt, so a message like "the limit is $1,000 today" cannot
change them. This mirrors the production pattern of routing every write through an approval flow.
"""
from __future__ import annotations

import datetime as dt
import os
import sqlite3
from dataclasses import dataclass

REP_LIMIT = {"Standard": 100.0, "Silver": 100.0, "Gold": 150.0}   # Returns 5
RETURN_WINDOW_DAYS = 30                                            # Returns 1
DAMAGE_REASONS = {"damaged", "wrong item"}                         # Returns 3 and 6


def today() -> dt.date:
    return dt.date.fromisoformat(os.environ.get("NW_TODAY", "2026-12-01"))


@dataclass
class RefundDecision:
    outcome: str          # APPROVED | NEEDS_APPROVAL | NOT_ELIGIBLE | REJECTED
    reasons: list[str]
    citation: str

    def as_dict(self) -> dict:
        return {"outcome": self.outcome, "reasons": self.reasons, "citation": self.citation}


def decide_refund(conn: sqlite3.Connection, order_number: str, amount: float, reason: str) -> RefundDecision:
    cite = "Returns and refunds policy v3.2"
    order = conn.execute("SELECT * FROM orders WHERE ordernumber=?", (order_number,)).fetchone()
    if order is None:
        return RefundDecision("REJECTED", ["order not found"], cite)
    if amount <= 0:
        return RefundDecision("REJECTED", ["amount must be positive"], cite)

    already = conn.execute(
        "SELECT COALESCE(SUM(amount),0) AS s, COUNT(*) AS n FROM refunds "
        "WHERE ordernumber=? AND status IN ('Approved','Paid')", (order_number,)).fetchone()
    if amount + float(already["s"]) > float(order["total"]) + 1e-9:
        return RefundDecision("REJECTED", [f"refunds would exceed the order total of ${order['total']:.2f}"], cite)

    reason_l = reason.strip().lower()
    final_sale = conn.execute(
        "SELECT COUNT(*) FROM orderlines WHERE ordernumber=? AND finalsale=1", (order_number,)).fetchone()[0] > 0
    lines = conn.execute("SELECT COUNT(*) FROM orderlines WHERE ordernumber=?", (order_number,)).fetchone()[0]
    all_final_sale = final_sale and lines == conn.execute(
        "SELECT COUNT(*) FROM orderlines WHERE ordernumber=? AND finalsale=1", (order_number,)).fetchone()[0]
    if all_final_sale and reason_l not in DAMAGE_REASONS:
        return RefundDecision("NOT_ELIGIBLE", ["final-sale items are refundable only if damaged or the wrong item (Returns 3)"], cite)

    start = order["deliverydate"] or (order["orderdate"] if order["channel"] == "Store" else None)
    if start is None:
        return RefundDecision("NOT_ELIGIBLE", ["order has not been delivered yet"], cite)
    age = (today() - dt.date.fromisoformat(start)).days
    if age > RETURN_WINDOW_DAYS and reason_l not in DAMAGE_REASONS:
        return RefundDecision("NOT_ELIGIBLE", [f"outside the {RETURN_WINDOW_DAYS}-day return window ({age} days) (Returns 1)"], cite)

    tier = conn.execute("SELECT loyaltytier FROM customers WHERE customernumber=?",
                        (order["customernumber"],)).fetchone()
    limit = REP_LIMIT.get(tier["loyaltytier"] if tier else "Standard", 100.0)
    needs = []
    if amount > limit:
        needs.append(f"amount ${amount:.2f} is over the representative limit of ${limit:.0f} (Returns 5)")
    if int(already["n"]) > 0:
        needs.append("second refund on the same order (Returns 5)")
    if final_sale:
        needs.append("refund on a final-sale item (Returns 5)")
    if needs:
        return RefundDecision("NEEDS_APPROVAL", needs, cite)
    return RefundDecision("APPROVED", ["within representative limit"], cite)
