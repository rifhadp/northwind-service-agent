"""System of record for the demo: an in-memory SQLite database seeded from ../data/*.csv.

Each conversation (and each eval trial) gets a fresh copy, so evals can check the final
database state the way tau-bench does. The CSVs are shared with the v1 Copilot Studio build.
"""
from __future__ import annotations

import csv
import os
import sqlite3
from pathlib import Path

DATA_DIR = Path(os.environ.get("NW_DATA_DIR", Path(__file__).resolve().parents[2] / "data"))

_TABLES = {
    "customers": ("customernumber TEXT PRIMARY KEY, fullname TEXT, email TEXT, loyaltytier TEXT"),
    "orders": ("ordernumber TEXT PRIMARY KEY, customernumber TEXT, orderdate TEXT, status TEXT, "
               "channel TEXT, total REAL, trackingnumber TEXT, deliverydate TEXT"),
    "orderlines": ("ordernumber TEXT, sku TEXT, productname TEXT, quantity INTEGER, unitprice REAL, "
                   "finalsale INTEGER"),
    "refunds": ("refundid TEXT PRIMARY KEY, ordernumber TEXT, caseid TEXT, amount REAL, reason TEXT, "
                "status TEXT, needsapproval INTEGER, createdon TEXT"),
    "cases": ("caseid TEXT PRIMARY KEY, ordernumber TEXT, customernumber TEXT, category TEXT, "
              "sentiment TEXT, createdon TEXT, createdbyagent INTEGER, conversationid TEXT, "
              "subject TEXT, priority TEXT"),
}

_BOOL = {"True": 1, "False": 0, "": 0}


def _coerce(table: str, row: dict) -> dict:
    out = dict(row)
    for k in ("finalsale", "needsapproval", "createdbyagent"):
        if k in out:
            out[k] = _BOOL.get(out[k], out[k])
    for k in ("total", "unitprice", "amount"):
        if k in out and out[k] != "":
            out[k] = float(out[k])
    if table == "cases":
        out.setdefault("subject", "")
        out.setdefault("priority", "Normal")
    return out


def _seed(conn: sqlite3.Connection) -> None:
    for table, cols in _TABLES.items():
        conn.execute(f"CREATE TABLE {table} ({cols})")
        path = DATA_DIR / f"{table}.csv"
        if not path.exists():
            continue
        with path.open(newline="", encoding="utf-8") as f:
            rows = [_coerce(table, r) for r in csv.DictReader(f)]
        if rows:
            keys = list(rows[0].keys())
            conn.executemany(
                f"INSERT INTO {table} ({','.join(keys)}) VALUES ({','.join('?' * len(keys))})",
                [tuple(r[k] for k in keys) for r in rows],
            )
    conn.commit()


_TEMPLATE: sqlite3.Connection | None = None


def new_store() -> sqlite3.Connection:
    """Return a fresh, isolated copy of the seeded database."""
    global _TEMPLATE
    if _TEMPLATE is None:
        _TEMPLATE = sqlite3.connect(":memory:", check_same_thread=False)
        _seed(_TEMPLATE)
    conn = sqlite3.connect(":memory:", check_same_thread=False)
    _TEMPLATE.backup(conn)
    conn.row_factory = sqlite3.Row
    return conn


def next_id(conn: sqlite3.Connection, table: str, key: str, prefix: str) -> str:
    rows = conn.execute(f"SELECT {key} FROM {table}").fetchall()
    nums = [int(r[0].split("-")[1]) for r in rows if r[0] and r[0].startswith(prefix)]
    return f"{prefix}{(max(nums) + 1) if nums else 1}"
