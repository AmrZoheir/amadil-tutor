"""Tokenising and chunking helpers."""
from __future__ import annotations

import re

_WORD = re.compile(r"[a-z0-9]+(?:'[a-z]+)?|[؀-ۿ]+|[=+\-×÷/°]", re.I)
STOP = {"the", "a", "an", "of", "to", "and", "is", "in", "on", "for", "it", "this", "that", "be", "are", "as",
        "with", "by", "at", "or", "we", "you", "your", "its", "if", "then", "so", "what", "which"}


def tokens(text: str) -> list[str]:
    return [t.lower() for t in _WORD.findall(text) if t.lower() not in STOP]


def chunk_paragraphs(text: str, max_chars: int = 1200, overlap: int = 150) -> list[str]:
    """Greedy paragraph packing with a small character overlap between chunks."""
    paras = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    chunks: list[str] = []
    cur = ""
    for p in paras:
        while len(p) > max_chars:  # hard-split very long paragraphs
            head, p = p[:max_chars], p[max_chars - overlap:]
            if cur:
                chunks.append(cur)
                cur = ""
            chunks.append(head)
        if len(cur) + len(p) + 2 <= max_chars:
            cur = f"{cur}\n\n{p}" if cur else p
        else:
            if cur:
                chunks.append(cur)
            tail = cur[-overlap:] if cur and overlap else ""
            cur = f"{tail}\n\n{p}" if tail else p
    if cur:
        chunks.append(cur)
    return chunks
