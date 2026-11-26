"""Embedders. `hashing` works offline (dev, tests, CI); swap to a hosted model for real retrieval quality.

Run the evaluation suite whenever the embedder changes — retrieval quality is part of tutor quality.
"""
from __future__ import annotations

import hashlib
from typing import Protocol

import httpx
import numpy as np

from app.core.config import Settings, get_settings
from app.rag.text import tokens


class Embedder(Protocol):
    name: str
    dim: int

    def embed(self, texts: list[str], kind: str = "document") -> np.ndarray: ...


class HashingEmbedder:
    """Deterministic feature hashing of unigrams + bigrams (signed), L2-normalised. No network, no model."""

    def __init__(self, dim: int = 1024):
        self.dim = dim
        self.name = f"hashing-{dim}"

    def _vec(self, text: str) -> np.ndarray:
        v = np.zeros(self.dim, dtype=np.float32)
        toks = tokens(text)
        feats = toks + [f"{a}_{b}" for a, b in zip(toks, toks[1:])]
        for f in feats:
            h = int.from_bytes(hashlib.blake2b(f.encode(), digest_size=8).digest(), "little")
            v[h % self.dim] += 1.0 if (h >> 63) & 1 else -1.0
        n = np.linalg.norm(v)
        return v / n if n else v

    def embed(self, texts: list[str], kind: str = "document") -> np.ndarray:
        return np.stack([self._vec(t) for t in texts]) if texts else np.zeros((0, self.dim), np.float32)


class VoyageEmbedder:
    """Hosted embeddings (multilingual — useful once Arabic content is indexed)."""

    def __init__(self, settings: Settings):
        if not settings.voyage_api_key:
            raise RuntimeError("TUTOR_VOYAGE_API_KEY is not set")
        self._key, self._model = settings.voyage_api_key, settings.voyage_model
        self.dim = settings.rag_embedding_dim
        self.name = f"voyage:{self._model}"

    def embed(self, texts: list[str], kind: str = "document") -> np.ndarray:
        out: list[list[float]] = []
        for i in range(0, len(texts), 64):
            r = httpx.post("https://api.voyageai.com/v1/embeddings",
                           headers={"Authorization": f"Bearer {self._key}"},
                           json={"input": texts[i:i + 64], "model": self._model, "input_type": kind},
                           timeout=60)
            r.raise_for_status()
            out += [d["embedding"] for d in r.json()["data"]]
        arr = np.asarray(out, dtype=np.float32)
        return arr / np.clip(np.linalg.norm(arr, axis=1, keepdims=True), 1e-9, None)


def get_embedder(settings: Settings | None = None) -> Embedder:
    s = settings or get_settings()
    if s.rag_embedder == "hashing":
        return HashingEmbedder(s.rag_embedding_dim)
    if s.rag_embedder == "voyage":
        return VoyageEmbedder(s)
    raise ValueError(f"unknown embedder {s.rag_embedder!r}")
