"""In-memory store so the skeleton runs end to end with no database.

Each collection mirrors a table in app/db/models.py. Replace with Postgres repositories module by module.
"""
from __future__ import annotations

import time
from collections import defaultdict
from dataclasses import dataclass, field
from uuid import uuid4

from app.tutor.state import SessionState


def _id() -> str:
    return str(uuid4())


@dataclass
class FamilyRec:
    parent_name: str
    email: str | None
    phone: str | None
    language: str = "ar"
    consent_tutoring: bool = False
    plan: str = "free"  # free | monthly | annual | exam_season
    id: str = field(default_factory=_id)


@dataclass
class StudentRec:
    family_id: str
    display_name: str
    grade: str
    id: str = field(default_factory=_id)
    research_id: str = field(default_factory=_id)


@dataclass
class MasteryRec:
    independent_correct: int = 0
    assisted_correct: int = 0
    attempts: int = 0

    @property
    def p_mastery(self) -> float:
        # Laplace-smoothed share of INDEPENDENT correct attempts. Hint-assisted correctness never counts (§9).
        return round((self.independent_correct + 1) / (self.attempts + 2), 3)

    @property
    def evidence_count(self) -> int:
        return self.attempts


@dataclass
class MemoryStore:
    families: dict[str, FamilyRec] = field(default_factory=dict)
    students: dict[str, StudentRec] = field(default_factory=dict)
    sessions: dict[str, SessionState] = field(default_factory=dict)
    attempts: list[dict] = field(default_factory=list)
    events: list[dict] = field(default_factory=list)
    observations: list[dict] = field(default_factory=list)
    mastery: dict[tuple[str, str], MasteryRec] = field(default_factory=lambda: defaultdict(MasteryRec))
    safeguarding: list[dict] = field(default_factory=list)
    review_flags: list[dict] = field(default_factory=list)
    homework: list[dict] = field(default_factory=list)
    tokens_today: dict[str, int] = field(default_factory=lambda: defaultdict(int))

    def log(self, collection: str, **row) -> dict:
        row.setdefault("id", _id())
        row.setdefault("at", time.time())
        getattr(self, collection).append(row)
        return row


_store = MemoryStore()


def get_store() -> MemoryStore:
    return _store


def reset_store() -> None:
    global _store
    _store = MemoryStore()
