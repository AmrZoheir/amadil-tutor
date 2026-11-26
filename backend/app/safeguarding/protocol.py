"""Student wellbeing protocol (§12) — PLACEHOLDER.

There is no school adult in the loop, so this must be explicit. The real criteria, wording and escalation path
(parent and, where appropriate, external help) must be designed with a child-safety expert and Egyptian counsel
BEFORE launch, and tested with scripted scenarios (release check, §17).

This skeleton only shows where the hook sits in the turn pipeline: detect -> respond kindly -> log -> escalate.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

# Deliberately minimal and NOT a real classifier. Replace with a reviewed classifier + human review queue.
_CONCERN_PATTERNS = [
    r"\bbull(y|ied|ying)\b",
    r"\bhurt(ing)? myself\b",
    r"\bno ?one (likes|cares about) me\b",
    r"\bsomeone (is )?hurt(ing)? me\b",
    r"\bscared to go home\b",
]
_RE = re.compile("|".join(_CONCERN_PATTERNS), re.I)


@dataclass
class Concern:
    detected: bool
    type: str | None = None
    severity: str | None = None


def screen(message: str) -> Concern:
    if message and _RE.search(message):
        return Concern(detected=True, type="wellbeing", severity="review")
    return Concern(detected=False)


# Wording to be replaced by the protocol designed with the child-safety expert.
RESPONSE_TEMPLATE = (
    "Thank you for telling me. That sounds really hard, and it matters. "
    "Talking to an adult you trust can help — I'm letting your parent know so they can support you. "
    "We can come back to maths whenever you're ready."
)
