"""Vector + keyword (hybrid) store, fused with reciprocal-rank fusion.

InMemoryVectorStore persists to a folder (chunks.jsonl + vectors.npy + meta.json) so dev needs no database.
PgVectorStore (pg_store.py) is the production path over the `rag_chunks` table.
"""
from __future__ import annotations

import json
import math
from collections import Counter
from collections.abc import Callable
from pathlib import Path
from typing import Protocol

import numpy as np

from app.rag.schema import Chunk, Hit
from app.rag.text import tokens

RRF_K = 60
Filter = Callable[[Chunk], bool]


class VectorStore(Protocol):
    def upsert(self, chunks: list[Chunk], vectors: np.ndarray) -> None: ...
    def search(self, qvec: np.ndarray, qtext: str, k: int, flt: Filter | None = None) -> list[Hit]: ...
    def get(self, chunk_id: str) -> Chunk | None: ...
    def __len__(self) -> int: ...


class _BM25:
    def __init__(self, docs: list[list[str]], k1: float = 1.4, b: float = 0.75):
        self.k1, self.b = k1, b
        self.tf = [Counter(d) for d in docs]
        self.len = [len(d) for d in docs]
        self.avg = (sum(self.len) / len(docs)) if docs else 0
        df = Counter(t for d in docs for t in set(d))
        n = len(docs)
        self.idf = {t: math.log(1 + (n - f + 0.5) / (f + 0.5)) for t, f in df.items()}

    def scores(self, q: list[str]) -> np.ndarray:
        out = np.zeros(len(self.tf), dtype=np.float32)
        for i, tf in enumerate(self.tf):
            s = 0.0
            for t in q:
                if t in tf:
                    f = tf[t]
                    s += self.idf[t] * f * (self.k1 + 1) / (f + self.k1 * (1 - self.b + self.b * self.len[i] / self.avg))
            out[i] = s
        return out


class InMemoryVectorStore:
    def __init__(self, dim: int, embedder_name: str = ""):
        self.dim, self.embedder_name = dim, embedder_name
        self.chunks: list[Chunk] = []
        self.vectors = np.zeros((0, dim), dtype=np.float32)
        self._by_id: dict[str, int] = {}
        self._bm25: _BM25 | None = None

    def __len__(self) -> int:
        return len(self.chunks)

    def upsert(self, chunks: list[Chunk], vectors: np.ndarray) -> None:
        for c, v in zip(chunks, vectors):
            if c.id in self._by_id:
                i = self._by_id[c.id]
                self.chunks[i], self.vectors[i] = c, v
            else:
                self._by_id[c.id] = len(self.chunks)
                self.chunks.append(c)
                self.vectors = np.vstack([self.vectors, v[None, :]])
        self._bm25 = None

    def get(self, chunk_id: str) -> Chunk | None:
        i = self._by_id.get(chunk_id)
        return self.chunks[i] if i is not None else None

    def search(self, qvec: np.ndarray, qtext: str, k: int, flt: Filter | None = None) -> list[Hit]:
        if not self.chunks:
            return []
        if self._bm25 is None:
            self._bm25 = _BM25([tokens(c.text) for c in self.chunks])
        allowed = np.array([flt(c) if flt else True for c in self.chunks])
        if not allowed.any():
            return []
        vs = self.vectors @ qvec
        ks = self._bm25.scores(tokens(qtext))
        vs[~allowed], ks[~allowed] = -np.inf, -np.inf
        depth = min(len(self.chunks), max(k * 5, 20))
        v_order = [i for i in np.argsort(-vs)[:depth] if allowed[i]]
        k_order = [i for i in np.argsort(-ks)[:depth] if allowed[i] and ks[i] > 0]
        fused: dict[int, float] = {}
        vr = {i: r for r, i in enumerate(v_order)}
        kr = {i: r for r, i in enumerate(k_order)}
        for i in set(vr) | set(kr):
            fused[i] = (1 / (RRF_K + vr[i] + 1) if i in vr else 0) + (1 / (RRF_K + kr[i] + 1) if i in kr else 0)
        best = sorted(fused, key=lambda i: -fused[i])[:k]
        return [Hit(chunk=self.chunks[i], score=fused[i], vector_rank=vr.get(i), keyword_rank=kr.get(i))
                for i in best]

    # ---- persistence ----
    def save(self, folder: Path) -> None:
        folder.mkdir(parents=True, exist_ok=True)
        with (folder / "chunks.jsonl").open("w", encoding="utf-8") as f:
            for c in self.chunks:
                f.write(c.model_dump_json() + "\n")
        np.save(folder / "vectors.npy", self.vectors)
        (folder / "meta.json").write_text(json.dumps({"dim": self.dim, "embedder": self.embedder_name,
                                                      "count": len(self.chunks)}, indent=2))

    @classmethod
    def load(cls, folder: Path) -> "InMemoryVectorStore":
        meta = json.loads((folder / "meta.json").read_text())
        st = cls(meta["dim"], meta["embedder"])
        lines = (folder / "chunks.jsonl").read_text(encoding="utf-8").splitlines()
        chunks = [Chunk.model_validate_json(line) for line in lines if line.strip()]
        st.upsert(chunks, np.load(folder / "vectors.npy"))
        return st
