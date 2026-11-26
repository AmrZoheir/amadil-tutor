"""Audience-aware retrieval. The rights filter is enforced here, not left to callers."""
from __future__ import annotations

import logging
from functools import lru_cache
from typing import Literal

from app.core.config import get_settings
from app.rag.embeddings import Embedder, get_embedder
from app.rag.schema import Chunk, Hit, Kind
from app.rag.store import InMemoryVectorStore, VectorStore

log = logging.getLogger(__name__)
Audience = Literal["tutor", "student", "author"]

# tutor  = context for a student-facing reply;   student = something shown directly (e.g. a figure)
# author = content team / authoring tools (may see reference-only material)
AUDIENCE_RIGHTS: dict[str, set[str]] = {
    "tutor": {"student_facing"},
    "student": {"student_facing"},
    "author": {"student_facing", "reference_only"},
}


class Retriever:
    def __init__(self, store: VectorStore, embedder: Embedder):
        self.store, self.embedder = store, embedder

    def retrieve(self, query: str, audience: Audience = "tutor", objective_ids: list[str] | None = None,
                 kinds: set[Kind] | None = None, k: int | None = None, exclude_ids: set[str] | None = None,
                 strict_objective: bool = False) -> list[Hit]:
        k = k or get_settings().rag_top_k
        allowed = AUDIENCE_RIGHTS[audience]
        exclude = exclude_ids or set()
        objs = set(objective_ids or [])

        def base(c: Chunk) -> bool:
            return c.rights in allowed and (kinds is None or c.kind in kinds) and c.id not in exclude

        qvec = self.embedder.embed([query], kind="query")[0]
        if objs:
            hits = self.store.search(qvec, query, k, lambda c: base(c) and bool(objs & set(c.objective_ids)))
            if hits or strict_objective:
                return hits
        return self.store.search(qvec, query, k, base)

    def get(self, chunk_id: str) -> Chunk | None:
        return self.store.get(chunk_id)


def load_or_build_store() -> InMemoryVectorStore:
    """Load the persisted index if present and built with the current embedder; otherwise build from content."""
    s = get_settings()
    emb = get_embedder(s)
    meta = s.rag_index_dir / "meta.json"
    if meta.exists():
        st = InMemoryVectorStore.load(s.rag_index_dir)
        if st.embedder_name == emb.name:
            return st
        log.warning("RAG index built with %s, current embedder %s — rebuilding content index",
                    st.embedder_name, emb.name)
    from app.rag.content_index import build_content_chunks
    chunks = build_content_chunks(s.content_root)
    st = InMemoryVectorStore(emb.dim, emb.name)
    st.upsert(chunks, emb.embed([c.text for c in chunks]))
    return st


@lru_cache
def get_retriever() -> Retriever:
    return Retriever(load_or_build_store(), get_embedder())
