from app.verify.sympy_verifier import (
    check_answer,
    equivalent,
    false_arithmetic_claims,
    looks_like_answer,
    solve_problem_text,
)


def test_equivalent_forms():
    assert equivalent("5", "x = 5")
    assert equivalent("10/2", "5")
    assert equivalent("0.5", "1/2")
    assert not equivalent("25/3", "5")


def test_check_answer():
    assert check_answer("x=5", "5").correct
    assert not check_answer("x = 6", "5").correct
    assert not check_answer("", "5").parsed


def test_looks_like_answer_rejects_prose():
    assert looks_like_answer("x = 5")
    assert looks_like_answer("-3/2")
    assert not looks_like_answer("subtract 5 from both sides")
    assert not looks_like_answer("I think about 5")


def test_solve_problem_text():
    assert solve_problem_text("Solve for x: 3x + 5 = 20") == ["5"]
    assert solve_problem_text("Solve: 2(x - 4) = 10") == ["9"]
    assert solve_problem_text("What is the area of a circle?") is None


def test_false_arithmetic_claims():
    assert false_arithmetic_claims("Since 20 - 5 = 15, we continue.") == []
    assert false_arithmetic_claims("Note that 20 - 5 = 14.") == ["20 - 5 = 14"]
