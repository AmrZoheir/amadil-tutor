"""Safe templates per move. Used when generation fails a check, and by the FakeProvider in dev/tests."""
from __future__ import annotations

from app.content.glossary import clarify
from app.content.schema import Item
from app.safeguarding.protocol import RESPONSE_TEMPLATE
from app.tutor.moves import Move, ReasoningMove
from app.tutor.policy import Decision


def reask(awaiting: str, v: str) -> str:
    """Bring the student back to the step they were on."""
    return {
        "estimate": f"Now, about how big do you think {v} should be?",
        "plan": "Now, what's your plan — which step would you do first?",
        "attempt": f"When you're ready, have a go and tell me what you get for {v}.",
        "reflection": "Now — how could you check your answer?",
    }.get(awaiting, "")


def render(decision: Decision, item: Item, student_answer: str | None = None, awaiting: str = "attempt") -> str:
    v = item.variable
    m = decision.move
    if m == Move.CLARIFY:
        explained = clarify(student_answer or "")
        head = explained or "Good question! Which word or symbol is confusing? Tell me and I'll explain it."
        return f"{head} {reask(awaiting, v)}".strip() if explained else head
    if m == Move.REDIRECT:
        return ("I can't share answers or hidden solutions — but I can help you find it yourself, and that's what "
                f"makes it stick. {reask(awaiting, v)}").strip()
    if m == Move.REASONING_PROMPT and decision.variant == "explain_guess":
        return "Before your next try: how did you get your last answer? Tell me the step you used."
    if m == Move.REASONING_PROMPT and decision.variant == "no_estimate":
        return "Let's plan it. Which step would you do first, and why does it make sense here?"
    if m == Move.ESCALATE_TO_PARENT:
        return RESPONSE_TEMPLATE
    if m == Move.REASONING_PROMPT and decision.reasoning_move == ReasoningMove.ESTIMATE:
        return f"Before you solve it, about how big do you think {v} should be? A rough guess is fine."
    if m == Move.REASONING_PROMPT:
        return "Good. What's your plan — which step would you do first, and why does it make sense here?"
    if m == Move.DIAGNOSTIC_QUESTION and item.diagram is not None:
        return (f"Let's test that against the figure. If {v} were {student_answer}, would {v} look acute or obtuse? "
                "Does that match what you see in the picture?")
    if m == Move.DIAGNOSTIC_QUESTION:
        return (f"Let's test your answer. If {v} were {student_answer}, what would the left side come to? "
                "Does it match the right side?")
    if m == Move.HINT:
        return item.hints[decision.hint_level - 1]
    if m == Move.SIMPLER_SUBPROBLEM:
        return item.simpler_subproblem or "Let's take just the first step on its own. What could you undo first?"
    if m == Move.WORKED_SIMILAR_EXAMPLE and item.similar_example:
        steps = " → ".join(item.similar_example.steps)
        return (f"Here's a similar one worked out: {item.similar_example.problem}: {steps}. "
                "Now try the same steps on your problem.")
    if m == Move.WORKED_SIMILAR_EXAMPLE:
        return "Let's try a similar, smaller problem together first, then come back to yours."
    if m == Move.CONFIRM_AND_REFLECT:
        return "Yes — that works! How could you check it without redoing the whole problem?"
    if m == Move.BREAK_SUGGESTION:
        return "You've been working hard. A five-minute break might help — your progress is saved."
    if m == Move.ENCOURAGEMENT and decision.variant == "offer_easier":
        return ("This one is tricky — that's okay. Let's park it and warm up with an easier problem first. "
                "Tap “Choose another problem”, and we'll come back to this one.")
    if m == Move.ENCOURAGEMENT and decision.reasoning_move == ReasoningMove.PLAN_AND_JUSTIFY:
        return f"That sounds like a plan. Try it, and tell me what you get for {v}."
    if m == Move.ENCOURAGEMENT:
        return "Nice thinking — checking your own answer is exactly what strong problem-solvers do."
    return "Let's keep going. What do you notice about the problem?"
