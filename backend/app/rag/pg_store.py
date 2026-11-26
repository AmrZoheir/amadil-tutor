"""Production store over Postgres + pgvector (`rag_chunks` table in app/db/models.py).

Hybrid search: pgvector cosine distance (`<=>`) + Postgres full-text rank, fused with RRF in Python.
Add an HNSW index once the table is non-trivial:
    CREATE INDEX ON rag_chunks USING hnsw (embedding vector_cosine_ops);
    CREATE INDEX ON rag_chunks USING gin (to_tsvector('english', text));
NOTE: not exercised by the unit tests (no Postgres in CI yet) — run against docker compose before relying on it.
"""
from __future__ import annotations

import numpy as np
from sqlalchemy import text
from sqlalchemy.engine import Engine

from app.rag.schema import Chunk, Hit
from app.rag.store import RRF_K, Filter

_UPSERT = text("""
INSERT INTO rag_chunks (id, doc_id, source_title, kind, text, rights, content_version, objective_ids,
                        lesson_ref, page, figure_path, meta, embedding)
VALUES (:id, :doc_id, :source_title, :kind, :text, :rights, :content_version, CAST(:objective_ids AS json),
        :lesson_ref, :page, :figure_path, CAST(:meta AS json), CAST(:embedding AS vector))
ON CONFLICT (id) DO UPDATE SET text = EXCLUDED.text, rights = EXCLUDED.rights, meta = EXCLUDED.meta,
    objective_ids = EXCLUDED.objective_ids, embedding = EXCLUDED.embedding, content_version = EXCLUDED.content_version
""")


def _vec_literal(v: np.ndarray) -> str:
    return "[" + ",".join(f"{x:.6f}" for x in v.tolist()) + "]"


class PgVectorStore:
    def __init__(self, engine: Engine, rights_allowed: set[str] | None = None):
        self.engine = engine
        self.rights_allowed = rights_allowed

    def __len__(self) -> int:
        with self.engine.connect() as c:
            return int(c.execute(text("SELECT count(*) FROM rag_chunks")).scalar_one())

    def upsert(self, chunks: list[Chunk], vectors: np.ndarray) -> None:
        import json
        rows = [{**c.model_dump(exclude={"objective_ids", "meta"}), "objective_ids": json.dumps(c.objective_ids),
                 "meta": json.dumps(c.meta), "embedding": _vec_literal(v)} for c, v in zip(chunks, vectors)]
        with self.engine.begin() as conn:
            conn.execute(_UPSERT, rows)

    def get(self, chunk_id: str) -> Chunk | None:
        with self.engine.connect() as c:
            r = c.execute(text("SELECT * FROM rag_chunks WHERE id = :id"), {"id": chunk_id}).mappings().first()
        return _row_to_chunk(r) if r else None

    def search(self, qvec: np.ndarray, qtext: str, k: int, flt: Filter | None = None) -> list[Hit]:
        depth = max(k * 5, 20)
        rights = sorted(self.rights_allowed or {"student_facing", "reference_only"})
        with self.engine.connect() as c:
            vec_rows = c.execute(text(
                "SELECT * FROM rag_chunks WHERE rights = ANY(:rights) "
                "ORDER BY embedding <=> CAST(:q AS vector) LIMIT :n"),
                {"rights": rights, "q": _vec_literal(qvec), "n": depth}).mappings().all()
            kw_rows = c.execute(text(
                "SELECT *, ts_rank(to_tsvector('english', text), plainto_tsquery('english', :q)) AS r "
                "FROM rag_chunks WHERE rights = ANY(:rights) "
                "AND to_tsvector('english', text) @@ plainto_tsquery('english', :q) ORDER BY r DESC LIMIT :n"),
                {"rights": rights, "q": qtext, "n": depth}).mappings().all()
        chunks: dict[str, Chunk] = {}
        vr, kr = {}, {}
        for rank, r in enumerate(vec_rows):
            ch = _row_to_chunk(r)
            if flt is None or flt(ch):
                chunks[ch.id] = ch
                vr[ch.id] = len(vr)
        for rank, r in enumerate(kw_rows):
            ch = _row_to_chunk(r)
            if flt is None or flt(ch):
                chunks[ch.id] = ch
                kr[ch.id] = len(kr)
        fused = {i: (1 / (RRF_K + vr[i] + 1) if i in vr else 0) + (1 / (RRF_K + kr[i] + 1) if i in kr else 0)
                 for i in chunks}
        best = sorted(fused, key=lambda i: -fused[i])[:k]
        return [Hit(chunk=chunks[i], score=fused[i], vector_rank=vr.get(i), keyword_rank=kr.get(i)) for i in best]


def _row_to_chunk(r) -> Chunk:
    return Chunk(**{f: r[f] for f in Chunk.model_fields if f in r})
