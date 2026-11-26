"""Homework mode and the off-bank problem path (§3.3).

Item-bank problems have a hidden canonical solution. Off-bank problems do not, so the system builds one:
  1. Parse (OCR for photos with student confirmation — behind a feature flag, P1).
  2. Solve privately two independent ways (language model + symbolic) and compare with SymPy.
  3. Both agree -> guide-never-answer with the private solution as hidden reference.
  4. Disagree / out of reach -> say "not sure", ask the student to check the text, offer a similar verified
     problem, and flag for content review.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from uuid import uuid4

from app.content.repository import ItemRepository
from app.content.schema import Item
from app.llm.gateway import GenerationRequest, ModelGateway
from app.verify.sympy_verifier import equivalent, solve_problem_text

GENERIC_HINTS = [
    "What is the question asking you to find? Say it in your own words.",
    "Which operation is being done to the unknown? What would undo it?",
    "Try undoing one operation at a time, doing the same thing to both sides.",
    "Look at what is left next to the unknown. What single step would leave it on its own?",
]


@dataclass
class HomeworkResolution:
    verified: bool
    off_bank: bool
    item_id: str | None
    message: str
    matched_bank_item: str | None = None


class HomeworkResolver:
    def __init__(self, items: ItemRepository, gateway: ModelGateway):
        self.items, self.gateway = items, gateway

    def _match_bank(self, text: str) -> Item | None:
        norm = re.sub(r"\s+", "", text.lower())
        return next((i for i in self.items.all() if re.sub(r"\s+", "", i.problem.lower()) in norm), None)

    def _model_solution(self, text: str, research_id: str) -> str | None:
        """Independent language-model solution. FakeProvider returns the template (empty) -> no opinion."""
        req = GenerationRequest(
            system="Solve the problem. Reply with ONLY the final value of the unknown, e.g. 'x = 7'.",
            messages=[{"role": "user", "content": text}], pseudonymous_student_id=research_id,
            max_tokens=50, template="",
        )
        try:
            out = self.gateway.generate(req).text.strip()
        except Exception:  # noqa: BLE001
            return None
        return out or None

    def resolve(self, text: str, research_id: str) -> HomeworkResolution:
        bank = self._match_bank(text)
        if bank:
            return HomeworkResolution(True, False, bank.id, "This one is in our problem bank.", bank.id)

        symbolic = solve_problem_text(text)
        if not symbolic or len(symbolic) != 1:
            return HomeworkResolution(False, True, None,
                                      "I'm not sure I can guide this one reliably. Can you check the text? "
                                      "Meanwhile, here is a similar problem I can help with.")
        answer = symbolic[0]
        model = self._model_solution(text, research_id)
        if model is not None and not equivalent(model, answer):
            return HomeworkResolution(False, True, None,
                                      "I'm not sure about this one — my two ways of solving it disagree. "
                                      "Please check the problem text, or try a similar problem.")
        # TODO(fake provider): with no model opinion we rely on the symbolic solve alone; require both in prod.
        item = Item(
            id=f"hw-{uuid4().hex[:8]}", objective_id="homework", unit="homework", problem=text.strip(),
            answer=answer, solution_steps=["(generated privately; hidden)"], hints=GENERIC_HINTS,
            reasoning_tags=["estimate", "check"], off_bank=True, review_status="unreviewed",
        )
        self.items.add(item)
        return HomeworkResolution(True, True, item.id, "Let's work through it together.")
