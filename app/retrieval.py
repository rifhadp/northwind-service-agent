"""Vector search over the product catalog using pgvector."""
import os
from openai import OpenAI
from pgvector.psycopg2 import register_vector
from app.db import connect

EMBEDDING_MODEL = os.environ.get("EMBEDDING_MODEL", "text-embedding-3-small")
_client = None


def _openai():
    global _client
    if _client is None:
        _client = OpenAI()  # reads OPENAI_API_KEY
    return _client


def embed(text: str):
    """Return the embedding vector for a string."""
    resp = _openai().embeddings.create(model=EMBEDDING_MODEL, input=text)
    return resp.data[0].embedding


def search_products(query: str, k: int = 5):
    """Semantic search over products. Returns a list of dicts, closest first."""
    vec = embed(query)
    with connect() as conn:
        register_vector(conn)
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT p.product_id, p.product_name, c.category_name,
                       p.unit_price, p.units_in_stock, p.description,
                       1 - (p.embedding <=> %s::vector) AS similarity
                FROM products p
                LEFT JOIN categories c ON c.category_id = p.category_id
                WHERE p.embedding IS NOT NULL
                ORDER BY p.embedding <=> %s::vector
                LIMIT %s
                """,
                (vec, vec, k),
            )
            cols = [d[0] for d in cur.description]
            return [dict(zip(cols, row)) for row in cur.fetchall()]
