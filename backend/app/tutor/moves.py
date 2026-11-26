from enum import StrEnum


class Move(StrEnum):
    """What the tutor does next — chosen by the deterministic policy, never by the model (§4.3)."""
    DIAGNOSTIC_QUESTION = "diagnostic_question"
    REASONING_PROMPT = "reasoning_prompt"
    HINT = "hint"
    SIMPLER_SUBPROBLEM = "simpler_subproblem"
    WORKED_SIMILAR_EXAMPLE = "worked_similar_example"
    CONFIRM_AND_REFLECT = "confirm_and_reflect"
    ENCOURAGEMENT = "encouragement"
    BREAK_SUGGESTION = "break_suggestion"
    ESCALATE_TO_PARENT = "escalate_to_parent"
    CLARIFY = "clarify"  # answer a word/symbol question, don't move the problem forward
    REDIRECT = "redirect"  # decline answer-fishing / off-task / injection, return to the step


class ReasoningMove(StrEnum):
    """The seven critical-thinking moves (§5)."""
    ESTIMATE = "estimate"
    PLAN_AND_JUSTIFY = "plan_and_justify"
    CHECK = "check"
    FIND_THE_ERROR = "find_the_error"
    TEST_THE_LIMITS = "test_the_limits"
    COMPARE_METHODS = "compare_methods"
    EXPLAIN = "explain"


class Mode(StrEnum):
    MISSION = "mission"
    QUIZ_PREP = "quiz_prep"
    HOMEWORK = "homework"
    EXPLORE = "explore"


class Origin(StrEnum):
    PLANNED = "planned"
    VOLUNTARY = "voluntary"
    HOMEWORK = "homework"
