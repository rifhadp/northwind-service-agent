"""Read-only service analytics. Source is the Fabric SQL analytics endpoint in production
(set FABRIC_SQL_CONN), or the synthetic CSVs in ../data for local demos."""
import csv, os, datetime as dt
from collections import Counter, defaultdict

DATA = os.environ.get("NW_DATA_DIR", os.path.join(os.path.dirname(__file__), "..", "data"))
MAX_DAYS = 366  # guard against unbounded queries

def _rows(name):
    if os.environ.get("FABRIC_SQL_CONN"):
        import pyodbc  # production path: fixed, parameter-free views only (no SQL from the model)
        views = {"cases": "svc.v_cases", "refunds": "svc.v_refunds", "conversation_log": "svc.v_conversations"}
        with pyodbc.connect(os.environ["FABRIC_SQL_CONN"]) as cn:
            cur = cn.execute(f"SELECT * FROM {views[name]}")
            cols = [c[0] for c in cur.description]
            return [dict(zip(cols, map(str, r))) for r in cur.fetchall()]
    with open(os.path.join(DATA, f"{name}.csv"), newline="") as f:
        return list(csv.DictReader(f))

def _window(start, end):
    s, e = dt.date.fromisoformat(start), dt.date.fromisoformat(end)
    if e < s: raise ValueError("end_date is before start_date")
    if (e - s).days > MAX_DAYS: raise ValueError(f"date range is limited to {MAX_DAYS} days")
    return s, e

def _in(r, key, s, e): return s <= dt.date.fromisoformat(r[key]) <= e

def service_kpis(start_date, end_date):
    s, e = _window(start_date, end_date)
    logs = [r for r in _rows("conversation_log") if _in(r, "date", s, e)]
    n = len(logs)
    if not n: return {"conversations": 0, "note": "no conversations in range"}
    t = lambda k: sum(r[k] == "True" for r in logs)
    return {"start_date": start_date, "end_date": end_date, "conversations": n,
            "self_service_rate_pct": round(100 * t("resolved") / n, 1),
            "escalation_rate_pct": round(100 * t("escalated") / n, 1),
            "avg_handle_time_sec": round(sum(int(r["durationseconds"]) for r in logs) / n),
            "avg_csat": round(sum(int(r["csat"]) for r in logs) / n, 2),
            "prompt_injection_blocked": t("injectionblocked")}

def refund_summary(start_date, end_date):
    s, e = _window(start_date, end_date)
    rf = [r for r in _rows("refunds") if _in(r, "createdon", s, e)]
    by_status, by_reason = Counter(r["status"] for r in rf), defaultdict(float)
    for r in rf: by_reason[r["reason"]] += float(r["amount"])
    return {"refunds": len(rf), "total_amount": round(sum(float(r["amount"]) for r in rf), 2),
            "needed_manager_approval": sum(r["needsapproval"] == "True" for r in rf),
            "by_status": dict(by_status),
            "amount_by_reason": {k: round(v, 2) for k, v in sorted(by_reason.items(), key=lambda x: -x[1])}}

def top_case_categories(start_date, end_date, limit=5):
    s, e = _window(start_date, end_date)
    limit = max(1, min(int(limit), 10))
    cs = [r for r in _rows("cases") if _in(r, "createdon", s, e)]
    neg = Counter(r["category"] for r in cs if r["sentiment"] == "Negative")
    return [{"category": c, "cases": n, "negative_sentiment": neg[c]}
            for c, n in Counter(r["category"] for r in cs).most_common(limit)]

def weekly_case_trend(start_date, end_date):
    s, e = _window(start_date, end_date)
    wk = Counter()
    for r in _rows("cases"):
        d = dt.date.fromisoformat(r["createdon"])
        if s <= d <= e: wk[(d - dt.timedelta(days=d.weekday())).isoformat()] += 1
    return [{"week_starting": k, "cases": v} for k, v in sorted(wk.items())]
