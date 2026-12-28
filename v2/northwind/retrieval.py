"""Policy retrieval.

Two backends behind one function:
- "local" (default): BM25 over policy sections. No keys, no database; used by tests and CI.
- "pgvector": OpenAI embeddings stored in Postgres + pgvector (docker compose). Set
  NW_RETRIEVAL=pgvector, DATABASE_URL and OPENAI_API_KEY, then run `python -m northwind.retrieval --index`.

Every chunk carries a citation ("<policy title> > <section>") so answers can cite their source.
"""
from __future__ import annotations

import math
import os
import re
import sys
from collections import Counter
from functools import lru_cache
from pathlib import Path

POLICY_DIR = Path(os.environ.get("NW_POLICY_DIR", Path(__file__).resolve().parents[2] / "policies"))
_WORD = re.compile(r"[a-z0-9$]+")
EMBED_MODEL = os.environ.get("NW_EMBED_MODEL", "text-embedding-3-small")


@lru_cache(maxsize=1)
def load_chunks() -> list[dict]:
    chunks = []
    for path in sorted(POLICY_DIR.glob("*.md")):
        text = path.read_text(encoding="utf-8")
        title = text.splitlines()[0].lstrip("# ").strip()
        for sec in re.split(r"\n(?=## )", text)[1:]:
            head, _, body = sec.partition("\n")
            chunks.append({"doc": path.stem, "citation": f"{title} > {head.lstrip('# ').strip()}",
                           "content": body.strip()})
    return chunks


def _tok(s: str) -> list[str]:
    return _WORD.findall(s.lower())


def _bm25(query: str, k: int) -> list[dict]:
    chunks = load_chunks()
    docs = [_tok(c["citation"] + " " + c["content"]) for c in chunks]
    avg = sum(map(len, docs)) / max(len(docs), 1)
    df = Counter(t for d in docs for t in set(d))
    n = len(docs)
    scores = []
    for c, d in zip(chunks, docs):
        tf = Counter(d)
        s = 0.0
        for t in _tok(query):
            if t not in tf:
                continue
            idf = math.log(1 + (n - df[t] + 0.5) / (df[t] + 0.5))
            s += idf * tf[t] * 2.2 / (tf[t] + 1.2 * (0.25 + 0.75 * len(d) / avg))
        scores.append((s, c))
    ranked = [dict(c, score=round(s, 3)) for s, c in sorted(scores, key=lambda x: -x[0]) if s > 0]
    return ranked[:k]


def _embed(texts: list[str]) -> list[list[float]]:
    from openai import OpenAI
    return [d.embedding for d in OpenAI().embeddings.create(model=EMBED_MODEL, input=texts).data]


def _pgvector(query: str, k: int) -> list[dict]:
    import psycopg
    vec = _embed([query])[0]
    with psycopg.connect(os.environ["DATABASE_URL"]) as conn:
        rows = conn.execute(
            "SELECT doc, citation, content, 1 - (embedding <=> %s::vector) AS score "
            "FROM policy_chunks ORDER BY embedding <=> %s::vector LIMIT %s",
            (str(vec), str(vec), k)).fetchall()
    return [{"doc": r[0], "citation": r[1], "content": r[2], "score": round(float(r[3]), 3)} for r in rows]


def search(query: str, k: int = 3) -> list[dict]:
    if os.environ.get("NW_RETRIEVAL", "local") == "pgvector":
        return _pgvector(query, k)
    return _bm25(query, k)


def build_pgvector_index() -> int:
    import psycopg
    chunks = load_chunks()
    vecs = _embed([c["citation"] + "\n" + c["content"] for c in chunks])
    with psycopg.connect(os.environ["DATABASE_URL"]) as conn:
        conn.execute("CREATE EXTENSION IF NOT EXISTS vector")
        conn.execute(f"CREATE TABLE IF NOT EXISTS policy_chunks (doc text, citation text PRIMARY KEY, "
                     f"content text, embedding vector({len(vecs[0])}))")
        for c, v in zip(chunks, vecs):
            conn.execute("INSERT INTO policy_chunks VALUES (%s,%s,%s,%s::vector) ON CONFLICT (citation) "
                         "DO UPDATE SET content=EXCLUDED.content, embedding=EXCLUDED.embedding",
                         (c["doc"], c["citation"], c["content"], str(v)))
    return len(chunks)


if __name__ == "__main__":
    if "--index" in sys.argv:
        print(build_pgvector_index(), "policy chunks indexed in pgvector")
    else:
        for hit in search(" ".join(sys.argv[1:]) or "refund limit"):
            print(hit["score"], hit["citation"])
