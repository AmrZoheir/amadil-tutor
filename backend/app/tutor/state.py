from __future__ import annotations

import time
from dataclasses import dataclass, field
from uuid import uuid4

from app.tutor.moves import Mode, Origin


@dataclass
class SessionState:
    student_id: str
    research_id: str  # pseudonymous id — the only student identifier sent to model providers
    item_id: str
    mode: Mode = Mode.MISSION
    origin: Origin = Origin.VOLUNTARY
    id: str = field(default_factory=lambda: str(uuid4()))
    started_at: float = field(default_factory=time.time)
    last_turn_at: float = field(default_factory=time.time)

    hint_level: int = 0  # 0 = no hints yet; 1–4 hint ladder
    attempts: int = 0
    wrong_streak: int = 0
    estimate_done: bool = False
    awaiting: str = "estimate"  # estimate | attempt | reflection | done
    solved: bool = False
    solved_independently: bool = False
    last_misconception: str | None = None
    frustration: float = 0.0
    guess_check_asked: bool = False
    diagnosed: set[str] = field(default_factory=set)  # misconception codes already questioned this session
    stalled_turns: int = 0  # turns at the end of the ladder with no attempt  # asked "how did you get that?" during the current wrong streak
    history: list[dict] = field(default_factory=list)  # [{"role": "student"|"tutor", "text": str}]

    def minutes_elapsed(self) -> float:
        return (time.time() - self.started_at) / 60
