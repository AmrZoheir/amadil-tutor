"""Weekly parent report (§7). Never claims more than the evidence supports; every statement carries its count.

Delivered in Arabic via WhatsApp or email. The skeleton returns structured data; Arabic rendering lives in the
parent portal / notification templates.
"""
from __future__ import annotations

import time
from collections import Counter

from app.content.repository import ItemRepository
from app.store.memory import MemoryStore

WEEK = 7 * 24 * 3600
MIN_EVIDENCE_FOR_CLAIM = 3


def build_weekly_report(store: MemoryStore, items: ItemRepository, family_id: str) -> dict:
    since = time.time() - WEEK
    students = [s for s in store.students.values() if s.family_id == family_id]
    out = {"family_id": family_id, "generated_at": time.time(), "children": []}
    for st in students:
        sessions = [x for x in store.sessions.values() if x.student_id == st.id and x.started_at >= since]
        origins = Counter(x.origin.value for x in sessions)
        mastery = []
        for (sid, obj), rec in store.mastery.items():
            if sid != st.id:
                continue
            mastery.append({
                "objective_id": obj,
                "p_mastery": rec.p_mastery if rec.evidence_count >= MIN_EVIDENCE_FOR_CLAIM else None,
                "evidence_count": rec.evidence_count,
                "independent_correct": rec.independent_correct,
                "assisted_correct": rec.assisted_correct,
                "statement": "enough_evidence" if rec.evidence_count >= MIN_EVIDENCE_FOR_CLAIM else "too_early",
            })
        obs = [o for o in store.observations if o["student_id"] == st.id and o["at"] >= since]
        habits = {}
        for o in obs:
            h = habits.setdefault(o["move"], {"prompted": 0, "unprompted": 0, "clear": 0})
            h["unprompted" if not o["prompted"] else "prompted"] += 1
            h["clear"] += 1 if o["score"] == 2 else 0
        out["children"].append({
            "student_id": st.id,
            "display_name": st.display_name,
            "sessions": {"total": len(sessions), **origins},  # voluntary share is a key engagement gate (§13)
            "mastery": mastery,
            "reasoning_habits": habits,  # shown as trends, not grades; only unprompted counts as a habit
            "tonight_suggestion": "Ask your child to explain one step they solved this week.",
        })
    return out
