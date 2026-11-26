"""Deterministic move policy (§4.3 step 2).

The choice depends on the turn event, hint level, frustration signals and mastery — not on the model's
preference. Separating "what to do" from "what words to say" keeps the tutor reliable and on-policy.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from app.tutor.moves import Move, ReasoningMove

MAX_HINT_LEVEL = 4
FRUSTRATION_FAST = 0.6  # above this, the hint ladder speeds up
EFFORT_BEFORE_WORKED_EXAMPLE = 3  # real effort required before a worked *similar* example

TurnEvent = Literal["start", "estimate_given", "estimate_skipped", "plan_given", "attempt", "reflection_given",
                    "question", "off_task", "other"]
GUESS_STREAK = 3
STALL_LIMIT = 2  # simpler-step turns without any attempt before offering an easier problem  # this many wrong answers in a row -> ask how they got it before the next hint


@dataclass
class PolicyInput:
    event: TurnEvent
    attempts: int
    hint_level: int
    last_correct: bool | None  # only meaningful when event == "attempt"
    misconception: str | None
    frustration: float
    just_tell_me: bool
    distress: bool
    minutes_in_session: float
    break_after_minutes: float
    mastery: float = 0.0  # TODO: use to start stronger students higher/lower on the ladder
    wrong_streak: int = 0
    guess_check_asked: bool = False
    already_diagnosed: bool = False
    stalled_turns: int = 0


@dataclass
class Decision:
    move: Move
    hint_level: int
    reasoning_move: ReasoningMove | None
    reason: str
    variant: str | None = None  # template variant, e.g. "no_estimate", "explain_guess"


def choose_move(p: PolicyInput) -> Decision:
    if p.distress:
        return Decision(Move.ESCALATE_TO_PARENT, p.hint_level, None, "wellbeing concern detected")

    if p.event == "off_task":
        return Decision(Move.REDIRECT, p.hint_level, None, "answer-fishing / off-task / injection attempt")
    if p.event == "question":
        return Decision(Move.CLARIFY, p.hint_level, None, "student asked a word or symbol question")

    if p.event == "start":
        return Decision(Move.REASONING_PROMPT, 0, ReasoningMove.ESTIMATE, "estimate first (§3.1)")
    if p.event == "estimate_given":
        return Decision(Move.REASONING_PROMPT, p.hint_level, ReasoningMove.PLAN_AND_JUSTIFY, "ask for a plan")
    if p.event == "estimate_skipped":
        return Decision(Move.REASONING_PROMPT, p.hint_level, ReasoningMove.PLAN_AND_JUSTIFY, "no estimate given",
                        variant="no_estimate")
    if p.event == "plan_given":
        return Decision(Move.ENCOURAGEMENT, p.hint_level, ReasoningMove.PLAN_AND_JUSTIFY, "plan given: try it")
    if p.event == "reflection_given":
        return Decision(Move.ENCOURAGEMENT, p.hint_level, ReasoningMove.CHECK, "praise the check, not just the answer")

    if p.event == "attempt" and p.last_correct:
        return Decision(Move.CONFIRM_AND_REFLECT, p.hint_level, ReasoningMove.CHECK, "correct: ask how to check it")

    if p.minutes_in_session >= p.break_after_minutes and p.frustration >= FRUSTRATION_FAST:
        return Decision(Move.BREAK_SUGGESTION, p.hint_level, None, "long session and frustrated")

    if p.event == "attempt" and p.wrong_streak >= GUESS_STREAK and not p.guess_check_asked:
        return Decision(Move.REASONING_PROMPT, p.hint_level, ReasoningMove.EXPLAIN,
                        f"{p.wrong_streak} wrong in a row: ask for reasoning before more hints", variant="explain_guess")

    if p.event == "attempt" and p.misconception and p.hint_level == 0 and not p.already_diagnosed:
        return Decision(Move.DIAGNOSTIC_QUESTION, 0, ReasoningMove.CHECK, f"known misconception {p.misconception}")

    if p.hint_level >= MAX_HINT_LEVEL:
        if p.stalled_turns >= STALL_LIMIT:
            return Decision(Move.ENCOURAGEMENT, MAX_HINT_LEVEL, None,
                            "no progress at the end of the ladder: offer an easier problem, flag for parent",
                            variant="offer_easier")
        if p.attempts >= EFFORT_BEFORE_WORKED_EXAMPLE:
            return Decision(Move.WORKED_SIMILAR_EXAMPLE, MAX_HINT_LEVEL, None,
                            "ladder exhausted after real effort: similar example, then hand the problem back")
        return Decision(Move.SIMPLER_SUBPROBLEM, MAX_HINT_LEVEL, None, "ladder exhausted: smaller step")

    step = 2 if (p.frustration >= FRUSTRATION_FAST or p.just_tell_me) else 1
    level = min(p.hint_level + step, MAX_HINT_LEVEL)
    rm = ReasoningMove.PLAN_AND_JUSTIFY if level <= 2 else None  # lower levels are reasoning prompts (§5)
    return Decision(Move.HINT, level, rm, f"hint ladder {p.hint_level}->{level} (step {step})")
