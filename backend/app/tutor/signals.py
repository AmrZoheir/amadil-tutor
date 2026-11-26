"""Frustration signals (§6 Hint pacing). Each student's tolerance should eventually be learned; these are priors."""
from __future__ import annotations

import re
import time
from dataclasses import dataclass

from app.tutor.state import SessionState

_JUST_TELL_ME = re.compile(
    r"\b(just tell me|give me the answer|what'?s the answer|tell me the answer|i give up)\b|قولي الإجابة|قول الاجابة",
    re.I,
)
_DONT_KNOW = re.compile(r"^\s*(idk|i don'?t know|no idea|\?+|مش عارف)\s*$", re.I)


@dataclass
class Signals:
    just_tell_me: bool
    dont_know: bool
    rapid: bool
    frustration: float


def analyze(message: str, state: SessionState, now: float | None = None) -> Signals:
    now = now or time.time()
    jtm = bool(_JUST_TELL_ME.search(message or ""))
    dk = bool(_DONT_KNOW.match(message or ""))
    rapid = state.attempts > 0 and (now - state.last_turn_at) < 5
    f = state.frustration * 0.7  # decay
    f += 0.4 if jtm else 0
    f += 0.2 if dk else 0
    f += 0.2 if rapid else 0
    f += 0.3 if state.wrong_streak >= 3 else 0
    return Signals(just_tell_me=jtm, dont_know=dk, rapid=rapid, frustration=min(f, 1.0))
