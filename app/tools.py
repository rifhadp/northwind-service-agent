"""Agent tools. Read tools run immediately; the refund tool is gated by human approval."""
from decimal import Decimal
from langchain_core.tools import tool
from app.db import connect
from app.retrieval import search_products as _search


def _jsonable(v):
    return float(v) if isinstance(v, Decimal) else v


@tool
def search_products(query: str, k: int = 5) -> list:
    """Semantic search over the product catalog. Use for vague or descriptive
    product questions ("something sweet for tea", "Japanese ingredients").
    Returns products with name, category, price, stock and a similarity score."""
    rows = _search(query, k)
    return [{kk: _jsonable(vv) for kk, vv in r.items()} for r in rows]


@tool
def lookup_order(order_id: int) -> dict:
    """Look up one order by its numeric id: header, line items and a customer snapshot.
    Use for "where is order 10253", "what's on order 10248"."""
    with connect() as conn, conn.cursor() as cur:
        cur.execute(
            """SELECT o.order_id, o.order_date, o.shipped_date, o.ship_country, o.status,
                      c.customer_id, c.company_name, c.contact_name
               FROM orders o JOIN customers c ON c.customer_id = o.customer_id
               WHERE o.order_id = %s""",
            (order_id,),
        )
        row = cur.fetchone()
        if not row:
            return {"found": False, "order_id": order_id, "message": "No such order."}
        cols = [d[0] for d in cur.description]
        order = {c: (str(v) if v is not None else None) for c, v in zip(cols, row)}
        cur.execute(
            """SELECT p.product_name, d.quantity, d.unit_price, d.discount
               FROM order_details d JOIN products p ON p.product_id = d.product_id
               WHERE d.order_id = %s""",
            (order_id,),
        )
        items, total = [], 0.0
        for name, qty, price, disc in cur.fetchall():
            line = float(price) * qty * (1 - float(disc))
            total += line
            items.append({"product": name, "qty": qty, "unit_price": float(price),
                          "discount": float(disc), "line_total": round(line, 2)})
        order["found"] = True
        order["items"] = items
        order["order_total"] = round(total, 2)
        return order


@tool
def get_customer_history(customer_id: str) -> dict:
    """Profile and recent orders for a customer id (e.g. 'ALFKI'). Use for
    "what has this customer ordered", "is this a repeat customer"."""
    with connect() as conn, conn.cursor() as cur:
        cur.execute("SELECT customer_id, company_name, contact_name, country, city "
                    "FROM customers WHERE customer_id = %s", (customer_id,))
        row = cur.fetchone()
        if not row:
            return {"found": False, "customer_id": customer_id}
        cols = [d[0] for d in cur.description]
        cust = dict(zip(cols, row))
        cur.execute("""SELECT order_id, order_date, status, ship_country
                       FROM orders WHERE customer_id = %s
                       ORDER BY order_date DESC LIMIT 10""", (customer_id,))
        cust["found"] = True
        cust["recent_orders"] = [
            {"order_id": oid, "order_date": str(od), "status": st, "ship_country": sc}
            for oid, od, st, sc in cur.fetchall()
        ]
        return cust


@tool
def propose_refund(order_id: int, amount: float, reason: str) -> dict:
    """Propose a refund on an order. This NEVER issues the refund — it records a
    proposal that a human must approve. Use when a customer asks for money back."""
    return {
        "status": "PROPOSED",
        "order_id": order_id,
        "amount": round(float(amount), 2),
        "reason": reason,
        "note": "This refund is proposed only. A human must approve it before it is issued.",
    }


READ_TOOLS = [search_products, lookup_order, get_customer_history]
HITL_TOOLS = [propose_refund]
ALL_TOOLS = READ_TOOLS + HITL_TOOLS
