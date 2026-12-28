"""Create the schema, load the Northwind CSVs, and embed the product catalog.

Run once after Postgres is up:  python -m data.load_northwind
Idempotent: it upserts rows and (re)builds embeddings for products missing them.
"""
import csv
import os
from pathlib import Path

from pgvector.psycopg2 import register_vector
from app.db import connect, init_schema
from app.retrieval import embed

DATA = Path(__file__).parent / "northwind"


def _rows(name):
    with open(DATA / f"{name}.csv", newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def load():
    init_schema()
    with connect() as conn:
        register_vector(conn)
        cur = conn.cursor()

        for r in _rows("categories"):
            cur.execute(
                "INSERT INTO categories VALUES (%s,%s,%s) ON CONFLICT (category_id) DO NOTHING",
                (r["category_id"], r["category_name"], r["description"]),
            )
        for r in _rows("products"):
            cur.execute(
                """INSERT INTO products (product_id, product_name, category_id, unit_price,
                                         units_in_stock, discontinued, description)
                   VALUES (%s,%s,%s,%s,%s,%s,%s)
                   ON CONFLICT (product_id) DO UPDATE SET
                     product_name=EXCLUDED.product_name, description=EXCLUDED.description""",
                (r["product_id"], r["product_name"], r["category_id"], r["unit_price"],
                 r["units_in_stock"], r["discontinued"], r["description"]),
            )
        for r in _rows("customers"):
            cur.execute(
                "INSERT INTO customers VALUES (%s,%s,%s,%s,%s) ON CONFLICT (customer_id) DO NOTHING",
                (r["customer_id"], r["company_name"], r["contact_name"], r["country"], r["city"]),
            )
        for r in _rows("orders"):
            cur.execute(
                """INSERT INTO orders VALUES (%s,%s,%s,%s,%s,%s)
                   ON CONFLICT (order_id) DO NOTHING""",
                (r["order_id"], r["customer_id"], r["order_date"] or None,
                 r["shipped_date"] or None, r["ship_country"], r["status"]),
            )
        for r in _rows("order_details"):
            cur.execute(
                """INSERT INTO order_details VALUES (%s,%s,%s,%s,%s)
                   ON CONFLICT (order_id, product_id) DO NOTHING""",
                (r["order_id"], r["product_id"], r["unit_price"], r["quantity"], r["discount"]),
            )
        conn.commit()

        # embed products that don't have a vector yet
        cur.execute("SELECT product_id, product_name, description FROM products WHERE embedding IS NULL")
        todo = cur.fetchall()
        for pid, name, desc in todo:
            vec = embed(f"{name}. {desc or ''}")
            cur.execute("UPDATE products SET embedding = %s::vector WHERE product_id = %s", (vec, pid))
        conn.commit()
        print(f"Loaded Northwind data. Embedded {len(todo)} product(s).")


if __name__ == "__main__":
    if not os.environ.get("OPENAI_API_KEY"):
        raise SystemExit("OPENAI_API_KEY is required to embed the catalog. Set it in .env.")
    load()
