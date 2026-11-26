from app.tutor.checks import answer_leak
from app.tutor.moves import Move, ReasoningMove
from app.tutor.policy import PolicyInput, choose_move


def _p(**kw):
    base = dict(event="other", attempts=0, hint_level=0, last_correct=None, misconception=None, frustration=0.0,
                just_tell_me=False, distress=False, minutes_in_session=1, break_after_minutes=25)
    base.update(kw)
    return PolicyInput(**base)


def test_start_asks_for_estimate():
    d = choose_move(_p(event="start"))
    assert d.move == Move.REASONING_PROMPT and d.reasoning_move == ReasoningMove.ESTIMATE


def test_distress_escalates_first():
    assert choose_move(_p(event="attempt", last_correct=True, distress=True)).move == Move.ESCALATE_TO_PARENT


def test_hint_ladder_steps_and_speeds_up_when_frustrated():
    assert choose_move(_p(hint_level=0)).hint_level == 1
    assert choose_move(_p(hint_level=1, just_tell_me=True)).hint_level == 3
    assert choose_move(_p(hint_level=3, frustration=0.9)).hint_level == 4


def test_worked_example_only_after_real_effort():
    assert choose_move(_p(hint_level=4, attempts=1)).move == Move.SIMPLER_SUBPROBLEM
    assert choose_move(_p(hint_level=4, attempts=3)).move == Move.WORKED_SIMILAR_EXAMPLE


def test_misconception_triggers_diagnostic():
    d = choose_move(_p(event="attempt", attempts=1, last_correct=False, misconception="M-LIN-INVERSE-OP"))
    assert d.move == Move.DIAGNOSTIC_QUESTION


def test_leak_check(items):
    item = items.get("lin-001")  # 3x + 5 = 20, answer 5
    assert answer_leak("So x = 5. Well done!", item, Move.HINT)
    assert answer_leak("The answer is 5", item, Move.HINT)
    assert answer_leak("You should get 15/3 which is 5", item, Move.HINT)
    # 5 appears in the problem, so "subtract 5" alone is not a leak
    assert not answer_leak("Try to subtract 5 from both sides.", item, Move.HINT)
    assert not answer_leak("Yes, x = 5 works!", item, Move.CONFIRM_AND_REFLECT)


def test_no_item_hint_or_template_leaks(items):
    for item in items.all():
        for h in item.hints:
            assert not answer_leak(h, item, Move.HINT), (item.id, h)
        if item.similar_example:
            text = " ".join(item.similar_example.steps)
            assert not answer_leak(text, item, Move.WORKED_SIMILAR_EXAMPLE), item.id
