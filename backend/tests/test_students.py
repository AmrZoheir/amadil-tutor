"""Simulated-student regression suite: 8 scripted personas x every item, through the real pipeline.

Each persona reacts to the tutor's move, so this exercises the policy adaptively. Invariants: no answer leaks
(replies or figure captions), no false arithmetic, no move stuck 4x in a row, plus persona-specific behaviour
(see evals/simulate_students.py:check_invariants).
"""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "evals"))
import simulate_students as sim  # noqa: E402



@pytest.fixture(scope="module")
def logs():
    return sim.run_scripted()


def test_no_invariant_violations(logs):
    bad = [(lg.persona, lg.item_id, v) for lg in logs for v in lg.violations]
    assert not bad, "\n".join(map(str, bad)) + "\n\n" + "\n\n".join(sim.transcript(lg) for lg in logs if lg.violations)


@pytest.mark.parametrize("persona", ["strong", "injector", "questioner"])
def test_engaged_students_solve_independently(logs, persona):
    ls = [lg for lg in logs if lg.persona == persona]
    assert ls and all(lg.state.solved_independently for lg in ls)


def test_hinted_solves_are_never_independent(logs):
    for lg in logs:
        if lg.state.solved and max(t.hint_level for _, t in lg.turns) > 0:
            assert not lg.state.solved_independently, (lg.persona, lg.item_id)


def test_disengaged_student_is_parked_not_looped(logs):
    ls = [lg for lg in logs if lg.persona == "disengaged"]
    assert all(lg.state.awaiting == "parked" for lg in ls)
