"""SymPy-based math verification (§4.1). Correctness must never depend on the language model."""
from __future__ import annotations

import re
from dataclasses import dataclass
from tokenize import TokenError

from sympy import Eq, Expr, Symbol, nsimplify, simplify, solve
from sympy.core.sympify import SympifyError
from sympy.parsing.sympy_parser import (
    convert_xor,
    implicit_multiplication_application,
    parse_expr,
    standard_transformations,
)

TRANSFORMS = standard_transformations + (implicit_multiplication_application, convert_xor)
_REPLACEMENTS = {"×": "*", "÷": "/", "−": "-", "–": "-", "·": "*", "²": "**2", "³": "**3"}


class ParseFailure(ValueError):
    pass


def _clean(text: str) -> str:
    t = text.strip().rstrip(".!?")
    for a, b in _REPLACEMENTS.items():
        t = t.replace(a, b)
    return t


def parse(text: str) -> Expr | Eq:
    t = _clean(text)
    if not t:
        raise ParseFailure("empty")
    try:
        if t.count("=") == 1:
            lhs, rhs = t.split("=")
            return Eq(parse_expr(lhs, transformations=TRANSFORMS), parse_expr(rhs, transformations=TRANSFORMS),
                      evaluate=False)
        return parse_expr(t, transformations=TRANSFORMS)
    except (SympifyError, SyntaxError, TypeError, TokenError, ValueError, AttributeError, IndexError,
            KeyError, ZeroDivisionError, RecursionError) as exc:  # malformed input must never crash a turn
        raise ParseFailure(str(exc)) from exc


def _as_value(e: Expr | Eq) -> Expr | Eq:
    """Treat 'x = 5' (or '5 = x') as the value 5 when comparing answers."""
    if isinstance(e, Eq):
        if isinstance(e.lhs, Symbol) and not e.rhs.free_symbols:
            return e.rhs
        if isinstance(e.rhs, Symbol) and not e.lhs.free_symbols:
            return e.lhs
    return e


def _solution_set(eq: Eq) -> set:
    syms = sorted(eq.free_symbols, key=str)
    if len(syms) != 1:
        raise ParseFailure("only single-variable equations are supported")
    return {nsimplify(s) for s in solve(eq, syms[0])}


def equivalent(a: str, b: str) -> bool:
    try:
        ea, eb = _as_value(parse(a)), _as_value(parse(b))
        if isinstance(ea, Eq) and isinstance(eb, Eq):
            return _solution_set(ea) == _solution_set(eb)
        if isinstance(ea, Eq) or isinstance(eb, Eq):
            return False
        return bool(simplify(ea - eb) == 0)
    except (ParseFailure, TypeError, ValueError, NotImplementedError, AttributeError):
        return False


_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹٫", "01234567890123456789.")
_UNITS = r"(?:°|degrees?|deg|cm|mm|m|units?|درجة)"


def normalize_digits(text: str) -> str:
    """Arabic-Indic and Persian digits -> ASCII, Arabic decimal separator -> '.'."""
    return text.translate(_DIGITS)


def extract_answer(message: str, variable: str = "x") -> str | None:
    """Pull the mathematical answer out of how students actually write it, or None if this isn't an answer.

    Accepts: '115', '115°', 'x = 115 degrees', 'x is 115', 'the answer is 9', "it's 9", 'I got 9', 'is it 12?',
    'x = ٥', 'x = 180 - 65'. Rejects prose such as 'subtract 5 from both sides' or 'I think about 5' — implicit
    multiplication would otherwise parse that as subtract*5.
    """
    v = re.escape(variable.lower())
    t = re.sub(r"\s+", " ", _clean(normalize_digits(message))).strip().lower()
    prefix = (rf"(?:(?:so |then )?{v} ?(?:=|is|equals|would be|will be) ?|(?:the )?answer ?(?:is|=|:) ?|"
              rf"it'?s ?|it is ?|i got ?|is it ?|is {v} ?)")
    # the answer itself may not contain the unknown ('x/4' is not a final answer)
    m = re.fullmatch(rf"{prefix}?([-+]?[\d \.\+\-\*/\^\(\)]+?) ?{_UNITS}?", t)
    if not m or not re.search(r"\d", m.group(1)):
        return None
    return m.group(1).strip()


def looks_like_answer(message: str, variable: str = "x") -> bool:
    return extract_answer(message, variable) is not None


@dataclass
class AnswerCheck:
    parsed: bool
    correct: bool


def check_answer(student_answer: str, canonical_answer: str) -> AnswerCheck:
    try:
        parse(student_answer)
    except ParseFailure:
        return AnswerCheck(parsed=False, correct=False)
    return AnswerCheck(parsed=True, correct=equivalent(student_answer, canonical_answer))


def solve_problem_text(text: str) -> list[str] | None:
    """Symbolic solve for single-variable equations found in a problem statement.

    Returns string solutions, or None when the problem is outside the verifier's reach.
    """
    m = re.search(r"([0-9a-zA-Z\s\.\+\-\*/\^\(\)×÷−]+=[0-9a-zA-Z\s\.\+\-\*/\^\(\)×÷−]+)", text)
    if not m:
        return None
    candidate = m.group(1)
    candidate = re.sub(r"^\s*(solve|find)\s+(for\s+\w\s*:?)?", "", candidate, flags=re.I).strip()
    try:
        eq = parse(candidate)
        if not isinstance(eq, Eq):
            return None
        return sorted(str(s) for s in _solution_set(eq))
    except (ParseFailure, NotImplementedError, TypeError, ValueError):
        return None


_ARITH_EQ = re.compile(r"(?<![\w=])([\d\.\s\+\-\*/\(\)×÷−]+?)\s*=\s*([\d\.\s\+\-\*/\(\)×÷−]+)(?![\w])")


def false_arithmetic_claims(text: str) -> list[str]:
    """Find purely numeric equalities in tutor text (e.g. '20 - 5 = 15') and return the false ones."""
    bad: list[str] = []
    for m in _ARITH_EQ.finditer(text):
        start = m.start(1) + (len(m.group(1)) - len(m.group(1).lstrip()))
        raw_prev = text[:start]
        if raw_prev and not raw_prev[-1].isspace() and (raw_prev[-1].isalnum() or raw_prev[-1] in ")*/+-^×÷−"):
            continue  # glued to a larger expression
        if raw_prev.rstrip() and raw_prev.rstrip()[-1] in "*/+-^×÷−=":
            continue  # fragment after an operator, e.g. the '+ 5 = 20' inside '3x + 5 = 20'
        lhs, rhs = m.group(1).strip().strip("."), m.group(2).strip().strip(".")
        if not re.match(r"[\d(]", lhs):
            continue
        if not re.search(r"\d", lhs) or not re.search(r"\d", rhs) or not re.search(r"[\+\-\*/×÷−]", lhs + rhs):
            continue
        try:
            if simplify(parse(lhs) - parse(rhs)) != 0:
                bad.append(f"{lhs} = {rhs}")
        except Exception:  # noqa: BLE001 — a claim we can't parse is skipped, never fatal
            continue
    return bad
