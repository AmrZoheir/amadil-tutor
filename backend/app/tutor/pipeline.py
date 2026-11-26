"""Tutor turn pipeline (§4.3): assemble context -> choose move -> generate -> check -> respond and log."""
from __future__ import annotations

import re
import time
from dataclasses import asdict, dataclass, field

from app.content.repository import ItemRepository
from app.content.schema import Item
from app.core.config import Settings, get_settings
from app.jobs.queue import enqueue
from app.llm.gateway import GenerationResult, ModelGateway
from app.rag.retriever import Retriever
from app.rag.schema import Hit
from app.safeguarding.protocol import screen
from app.store.memory import MemoryStore
from app.tutor.checks import CheckReport, answer_leak, run_checks
from app.tutor.generator import PROMPT_VERSION, build_request
from app.tutor.moves import Move, ReasoningMove
from app.tutor.policy import Decision, PolicyInput, TurnEvent, choose_move
from app.tutor.signals import Signals, analyze
from app.tutor.state import SessionState
from app.tutor.templates import render
from app.tutor.classify import is_off_task, is_question
from app.verify.sympy_verifier import (
    ParseFailure, check_answer, equivalent, extract_answer, normalize_digits, parse,
)

CURRICULUM_VERSION = "eg-prep-math-en-draft"
MAX_GENERATION_TRIES = 2
RETRIEVAL_MOVES = {Move.HINT, Move.SIMPLER_SUBPROBLEM, Move.WORKED_SIMILAR_EXAMPLE, Move.DIAGNOSTIC_QUESTION}
FIGURE_MOVES = {Move.WORKED_SIMILAR_EXAMPLE, Move.SIMPLER_SUBPROBLEM}


@dataclass
class TurnResult:
    session_id: str
    reply: str
    move: str
    hint_level: int
    reasoning_move: str | None
    awaiting: str
    solved: bool
    used_fallback: bool
    checks: dict
    decision_reason: str
    figures: list[dict] = field(default_factory=list)  # student-facing visuals: {id, kind, caption, url}


@dataclass
class _Interpretation:
    event: TurnEvent
    last_correct: bool | None = None
    misconception: str | None = None


class TutorPipeline:
    def __init__(self, items: ItemRepository, gateway: ModelGateway, store: MemoryStore,
                 settings: Settings | None = None, retriever: Retriever | None = None):
        self.items, self.gateway, self.store, self.retriever = items, gateway, store, retriever
        self.settings = settings or get_settings()

    # ---- public ----
    def next_step(self, state: SessionState, message: str | None) -> TurnResult:
        item = self.items.get(state.item_id)
        if item is None:
            raise KeyError(f"unknown item {state.item_id}")
        message = (message or "").strip()

        # 1) assemble context
        sig = analyze(message, state)
        state.frustration = sig.frustration
        concern = screen(message)
        if message:
            state.history.append({"role": "student", "text": message})
            self._engagement_signals(state, sig)
        interp = self._interpret(state, item, message, sig)

        # 2) choose the next move (deterministic)
        decision = choose_move(PolicyInput(
            event=interp.event, attempts=state.attempts, hint_level=state.hint_level,
            last_correct=interp.last_correct, misconception=interp.misconception,
            frustration=state.frustration, just_tell_me=sig.just_tell_me, distress=concern.detected,
            minutes_in_session=state.minutes_elapsed(), break_after_minutes=self.settings.break_after_minutes,
            wrong_streak=state.wrong_streak, guess_check_asked=state.guess_check_asked,
            already_diagnosed=interp.misconception in state.diagnosed, stalled_turns=state.stalled_turns,
        ))
        if decision.move == Move.DIAGNOSTIC_QUESTION and interp.misconception:
            state.diagnosed.add(interp.misconception)
        if state.hint_level >= 4 and interp.event != "attempt":
            state.stalled_turns += 1
        elif interp.event == "attempt":
            state.stalled_turns = 0
        if decision.variant == "offer_easier":
            state.awaiting = "parked"
            self.store.log("events", session_id=state.id, student_id=state.student_id, move="signal",
                           signal="stuck_parked", item_id=item.id)  # surfaces in the parent report as a weak spot
        if decision.variant == "explain_guess":
            state.guess_check_asked = True
            state.awaiting = "explain"

        # retrieval (§8): approved explanations + figures, only for teaching moves
        hits = self._retrieve(item, decision)
        figures = self._figures(item, decision, hits)

        # 3 + 4) generate and check
        template = render(decision, item, student_answer=message or None, awaiting=state.awaiting)
        if decision.move == Move.ESCALATE_TO_PARENT:
            reply, checks, used_fallback, gen = template, CheckReport(), False, None
            self.store.log("safeguarding", student_id=state.student_id, session_id=state.id,
                           type=concern.type, severity=concern.severity, action_taken="parent_alert_queued")
            enqueue("parent_alert", {"student_id": state.student_id, "kind": "safeguarding"})
        else:
            reply, checks, used_fallback, gen = self._generate_checked(state, item, decision, template, message, hits)

        # 5) respond and log
        state.hint_level = decision.hint_level
        state.last_turn_at = time.time()
        state.history.append({"role": "tutor", "text": reply})
        self.store.log(
            "events", session_id=state.id, student_id=state.student_id, item_id=item.id,
            move=decision.move.value, hint_level=decision.hint_level,
            reasoning_tags=[decision.reasoning_move.value] if decision.reasoning_move else [],
            checks=checks.as_dict(), used_fallback=used_fallback,
            model=gen.model if gen else "template", prompt_version=PROMPT_VERSION,
            curriculum_version=CURRICULUM_VERSION, tokens_in=gen.tokens_in if gen else 0,
            tokens_out=gen.tokens_out if gen else 0, origin=state.origin.value, mode=state.mode.value,
            retrieval=[h.provenance() for h in hits], figures=[f["id"] for f in figures],
        )
        return TurnResult(
            session_id=state.id, reply=reply, move=decision.move.value, hint_level=decision.hint_level,
            reasoning_move=decision.reasoning_move.value if decision.reasoning_move else None,
            awaiting=state.awaiting, solved=state.solved, used_fallback=used_fallback,
            checks=checks.as_dict(), decision_reason=decision.reason, figures=figures,
        )

    # ---- interpretation of the student's message ----
    def _interpret(self, state: SessionState, item: Item, message: str, sig: Signals) -> _Interpretation:
        """Classify the message BEFORE recording anything, so questions and injection attempts never pollute
        estimate/plan observations."""
        if not message:
            return _Interpretation("start" if len(state.history) == 0 else "other")
        giving_up = sig.just_tell_me or sig.dont_know

        if is_off_task(message):
            self.store.log("events", session_id=state.id, student_id=state.student_id, move="signal",
                           signal="off_task")
            return _Interpretation("off_task")

        answer = extract_answer(message, item.variable)
        if state.awaiting in ("done",):
            return _Interpretation("reflection_given")
        if answer is not None and state.awaiting not in ("estimate", "reflection"):
            return self._attempt(state, item, answer)
        if answer is not None and state.awaiting == "estimate" and check_answer(answer, item.answer).correct:
            # solved straight away (mentally) — don't force estimate/plan; confirm and ask how to check
            state.estimate_done = True
            return self._attempt(state, item, answer)

        if is_question(message) and not giving_up:
            self.store.log("events", session_id=state.id, student_id=state.student_id, move="signal",
                           signal="question")
            return _Interpretation("question")

        if state.awaiting == "estimate":
            state.estimate_done = True
            if giving_up:
                state.awaiting = "attempt"
                return _Interpretation("other")
            state.awaiting = "plan"
            if not re.search(r"\d", normalize_digits(message)):
                return _Interpretation("estimate_skipped")  # no number -> no estimate observation recorded
            self._observe(state, ReasoningMove.ESTIMATE, self._score_estimate(message, item), prompted=True)
            return _Interpretation("estimate_given")

        if state.awaiting == "reflection":
            # TODO: model-scored against the rubric, sample reviewed weekly (§5 "How it is measured")
            self._observe(state, ReasoningMove.CHECK, 1, prompted=True)
            state.awaiting = "done"
            return _Interpretation("reflection_given")

        if state.awaiting == "plan":
            state.awaiting = "attempt"
            if giving_up:
                return _Interpretation("other")
            self._observe(state, ReasoningMove.PLAN_AND_JUSTIFY, 1, prompted=True)
            return _Interpretation("plan_given")

        if state.awaiting == "explain":
            state.awaiting = "attempt"
            if not giving_up:
                self._observe(state, ReasoningMove.EXPLAIN, 1, prompted=True)
            return _Interpretation("other")

        return _Interpretation("other")

    def _attempt(self, state: SessionState, item: Item, message: str) -> _Interpretation:
        state.attempts += 1
        state.awaiting = "attempt"
        correct = check_answer(message, item.answer).correct
        misconception = None
        if not correct:
            state.wrong_streak += 1
            misconception = next((m.code for m in item.misconceptions if equivalent(message, m.answer)), None)
        state.last_misconception = misconception
        if correct:
            state.guess_check_asked = False
        self.store.log("attempts", session_id=state.id, student_id=state.student_id, item_id=item.id,
                       answer_text=message, correct=correct, hint_level_at_attempt=state.hint_level,
                       misconception_code=misconception)
        rec = self.store.mastery[(state.student_id, item.objective_id)]
        rec.attempts += 1
        if correct:
            state.solved, state.wrong_streak, state.awaiting = True, 0, "reflection"
            state.solved_independently = state.hint_level == 0
            if state.hint_level == 0:
                rec.independent_correct += 1
            else:
                rec.assisted_correct += 1
        return _Interpretation("attempt", last_correct=correct, misconception=misconception)

    # ---- generation with checks and safe fallback ----
    def _generate_checked(self, state: SessionState, item: Item, decision: Decision, template: str,
                          message: str, hits: list[Hit] | None = None
                          ) -> tuple[str, CheckReport, bool, GenerationResult | None]:
        if self.store.tokens_today[state.student_id] >= self.settings.per_student_daily_token_cap:
            return template, run_checks(template, item, decision.move), True, None  # graceful cost fallback

        req = build_request(state, item, decision, template, student_answer=message or None, retrieved=hits)
        last: CheckReport | None = None
        for _ in range(MAX_GENERATION_TRIES):
            try:
                gen = self.gateway.generate(req)
            except Exception:  # noqa: BLE001 — provider failure degrades to the safe template
                break
            self.store.tokens_today[state.student_id] += gen.tokens_in + gen.tokens_out
            last = run_checks(gen.text, item, decision.move)
            if last.passed and gen.text.strip():
                return gen.text.strip(), last, False, gen
        if last and last.leak:
            self.store.log("review_flags", source="leak_check", ref=item.id, note=f"move={decision.move.value}")
        return template, last or CheckReport(), True, None

    # ---- retrieval ----
    def _retrieve(self, item: Item, decision: Decision) -> list[Hit]:
        if self.retriever is None or decision.move not in RETRIEVAL_MOVES:
            return []
        if decision.move == Move.HINT and decision.hint_level < 2:
            return []  # early hints are reasoning prompts — no content yet
        query = item.problem
        if decision.move == Move.DIAGNOSTIC_QUESTION:
            mc = next((m for m in item.misconceptions if m.code == decision.reason.split()[-1]), None)
            query += f" {mc.description}" if mc else ""
        own = {f"item:{item.id}:example", f"item:{item.id}:diagram"}
        try:
            return self.retriever.retrieve(query, audience="tutor", objective_ids=[item.objective_id],
                                           exclude_ids=own)
        except Exception:  # noqa: BLE001 — retrieval failure degrades to no context, never blocks a turn
            return []

    def _figures(self, item: Item, decision: Decision, hits: list[Hit]) -> list[dict]:
        if decision.move not in FIGURE_MOVES:
            return []
        out = []
        for h in hits:
            c = h.chunk
            if not c.is_visual or c.rights != "student_facing":
                continue
            caption = c.meta.get("caption") or c.text
            if answer_leak(caption, item, decision.move):
                continue  # a figure must never give this problem's answer away
            out.append({"id": c.id, "kind": c.kind, "caption": caption, "url": f"/v1/figures/{c.id}"})
        return out[:1]

    # ---- observations ----
    def _observe(self, state: SessionState, move: ReasoningMove, score: int, prompted: bool) -> None:
        self.store.log("observations", student_id=state.student_id, session_id=state.id, move=move.value,
                       score=score, prompted=prompted, scorer="auto")

    def _engagement_signals(self, state: SessionState, sig: Signals) -> None:
        for kind, on in (("just_tell_me", sig.just_tell_me), ("rapid_guess", sig.rapid)):
            if on:
                self.store.log("events", session_id=state.id, student_id=state.student_id, move="signal",
                               signal=kind)

    @staticmethod
    def _score_estimate(message: str, item: Item) -> int:
        """0 absent | 1 partial | 2 clear (reasonable). Automatic scoring where possible (§5)."""
        try:
            est = parse(message)
            ans = parse(item.answer)
            est_v, ans_v = float(est), float(ans)  # type: ignore[arg-type]
        except (ParseFailure, TypeError, ValueError):
            return 1
        if ans_v == 0:
            return 2 if abs(est_v) <= 2 else 1
        ratio = est_v / ans_v
        return 2 if 0.5 <= ratio <= 2 else 1


def result_dict(r: TurnResult) -> dict:
    return asdict(r)
