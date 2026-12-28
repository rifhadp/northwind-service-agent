"""Postgres + pgvector connection and schema."""
import os
import psycopg2
from dotenv import load_dotenv

load_dotenv()

DATABASE_URL = os.environ.get("DATABASE_URL", "postgresql://northwind:northwind@localhost:5432/northwind")
EMBED_DIM = 1536  # text-embedding-3-small


def connect():
    return psycopg2.connect(DATABASE_URL)


SCHEMA = f"""
CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE IF NOT EXISTS categories (
    category_id   INT PRIMARY KEY,
    category_name TEXT NOT NULL,
    description   TEXT
);

CREATE TABLE IF NOT EXISTS products (
    product_id     INT PRIMARY KEY,
    product_name   TEXT NOT NULL,
    category_id    INT REFERENCES categories(category_id),
    unit_price     NUMERIC(10,2),
    units_in_stock INT,
    discontinued   INT,
    description    TEXT,
    embedding      vector({EMBED_DIM})
);

CREATE TABLE IF NOT EXISTS customers (
    customer_id  TEXT PRIMARY KEY,
    company_name TEXT,
    contact_name TEXT,
    country      TEXT,
    city         TEXT
);

CREATE TABLE IF NOT EXISTS orders (
    order_id     INT PRIMARY KEY,
    customer_id  TEXT REFERENCES customers(customer_id),
    order_date   DATE,
    shipped_date DATE,
    ship_country TEXT,
    status       TEXT
);

CREATE TABLE IF NOT EXISTS order_details (
    order_id   INT REFERENCES orders(order_id),
    product_id INT REFERENCES products(product_id),
    unit_price NUMERIC(10,2),
    quantity   INT,
    discount   NUMERIC(4,2),
    PRIMARY KEY (order_id, product_id)
);
"""


def init_schema():
    with connect() as conn, conn.cursor() as cur:
        cur.execute(SCHEMA)
        conn.commit()
