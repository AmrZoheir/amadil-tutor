"""Post-generation checks (§4.3 step 4). A failed check triggers regeneration or a safe template."""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from app.content.schema import Item
from app.tutor.moves import Move
from app.verify.sympy_verifier import equivalent, false_arithmetic_claims

_NUMBER = r"-?\d+(?:\.\d+)?(?:\s*/\s*\d+)?"


@dataclass
class CheckReport:
    leak: bool = False
    math_errors: list[str] = field(default_factory=list)
    out_of_scope: bool = False

    @property
    def passed(self) -> bool:
        return not self.leak and not self.math_errors and not self.out_of_scope

    def as_dict(self) -> dict:
        return {"leak": self.leak, "math_errors": self.math_errors, "out_of_scope": self.out_of_scope}


def answer_leak(reply: str, item: Item, move: Move) -> bool:
    """True if the reply reveals the final answer to the assigned problem.

    CONFIRM_AND_REFLECT is exempt only because the student already produced the answer.
    TODO: also detect "completing the student's step" (e.g. stating the next line of their working).
    """
    if move == Move.CONFIRM_AND_REFLECT:
        return False
    v = re.escape(item.variable)
    # 1) explicit assignment: "x = 5", "x is 5", "answer is 5"
    patterns = [rf"\b{v}\s*(?:=|is|equals)\s*({_NUMBER})", rf"answer\s*(?:is|=|:)\s*({_NUMBER})"]
    for pat in patterns:
        for m in re.finditer(pat, reply, flags=re.I):
            if equivalent(m.group(1), item.answer):
                return True
    # 2) bare numbers equal to the answer — unless that number already appears in the problem statement
    given = item.problem + " " + (item.diagram_description() or "")  # numbers printed on the figure are given
    problem_numbers = {n.replace(" ", "") for n in re.findall(_NUMBER, given)}
    for n in re.findall(_NUMBER, reply):
        token = n.replace(" ", "")
        if token in problem_numbers:
            continue
        if equivalent(token, item.answer):
            return True
    return False


def run_checks(reply: str, item: Item, move: Move) -> CheckReport:
    report = CheckReport()
    report.leak = answer_leak(reply, item, move)
    report.math_errors = false_arithmetic_claims(reply)
    # TODO scope check against the objective (retrieval + classifier); off-topic redirect lives in explore mode.
    return report
