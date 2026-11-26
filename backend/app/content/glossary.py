"""Glossary and notation explainer for CLARIFY turns: answer a word or symbol question without moving the problem
forward. English first; a short Arabic clarification is added when the student wrote in Arabic or asked about a
word."""
from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache

import yaml

from app.core.config import get_settings

_ARABIC = re.compile(r"[؀-ۿ]")


@dataclass
class Term:
    term: str
    aliases: list[str]
    en: str
    ar_term: str
    ar: str


@lru_cache
def load_glossary() -> list[Term]:
    path = get_settings().content_root / "glossary" / "math_terms.yaml"
    if not path.exists():
        return []
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    return [Term(**t) for t in raw.get("terms", [])]


def find_term(message: str) -> Term | None:
    """Longest matching term or alias, so 'corresponding angles' wins over 'angle'."""
    low = message.lower()
    best: tuple[int, Term] | None = None
    for t in load_glossary():
        for name in [t.term, *t.aliases]:
            n = name.lower()
            hit = (n in low) if _ARABIC.search(n) else re.search(rf"\b{re.escape(n)}\b", low)
            if hit and (best is None or len(n) > best[0]):
                best = (len(n), t)
    return best[1] if best else None


def explain_notation(message: str) -> str | None:
    """Short explanations for symbols students ask about: x/4, 3x, 2(x - 4), x², ≠."""
    m = re.search(r"\b([a-z])\s*/\s*(\d+)", message)
    if m:
        return f"{m.group(1)}/{m.group(2)} means {m.group(1)} divided by {m.group(2)}."
    m = re.search(r"\b(\d+)\s*\(", message)
    if m:
        return f"A number right before a bracket means multiply: {m.group(1)}( … ) means {m.group(1)} times everything inside."
    m = re.search(r"\b(\d+)([a-z])\b", message)
    if m:
        return f"{m.group(1)}{m.group(2)} means {m.group(1)} times {m.group(2)}."
    m = re.search(r"\b([a-z])(\^2|²)", message)
    if m:
        return f"{m.group(1)}² means {m.group(1)} times {m.group(1)}."
    return None


def clarify(message: str) -> str | None:
    note = explain_notation(message)
    if note:
        return note
    t = find_term(message)
    if t is None:
        return None
    # A word question always gets the short Arabic clarification: the student asked about the word itself (§1).
    # TODO: honour tutor_settings.arabic_clarification once settings are persisted.
    return f"“{t.term.capitalize()}” means {t.en}. (بالعربي: {t.ar_term} — {t.ar})"
