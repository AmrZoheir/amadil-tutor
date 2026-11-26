"""Item-bank schema (§8). Every item is written by a contracted teacher and reviewed by a second teacher."""
from pydantic import BaseModel, Field, model_validator


class Misconception(BaseModel):
    answer: str  # the wrong answer this misconception produces
    code: str  # e.g. "M-LIN-SIGN"
    description: str


class WorkedExample(BaseModel):
    problem: str
    steps: list[str]


class FindTheError(BaseModel):
    flawed_solution: list[str]
    error_step: int  # 1-based index into flawed_solution
    explanation: str


class Item(BaseModel):
    id: str
    objective_id: str
    unit: str
    problem: str
    lesson_ref: str | None = None  # e.g. "t1-2-2" — matches content/curriculum
    variable: str = "x"
    answer: str  # machine-checkable canonical answer — HIDDEN from the student
    solution_steps: list[str]  # canonical step-by-step solution — HIDDEN
    misconceptions: list[Misconception] = Field(default_factory=list)
    reasoning_tags: list[str] = Field(default_factory=list)
    difficulty: int = 1
    exam_style: bool = False
    hints: list[str] = Field(min_length=4, max_length=4)  # levels 1-2 reasoning prompts, 3-4 content hints
    simpler_subproblem: str | None = None
    similar_example: WorkedExample | None = None
    find_the_error: FindTheError | None = None
    diagram: dict | None = None  # structured diagram spec (app/diagrams/spec.py)
    review_status: str = "draft"
    off_bank: bool = False  # True for homework problems built at runtime

    @model_validator(mode="after")
    def _diagram_agrees_with_answer(self) -> "Item":
        """A diagram must be geometrically consistent, and if it determines the unknown, it must agree with the
        answer key — the figure itself verifies the item."""
        if self.diagram is None:
            return self
        from app.diagrams import parse_spec, true_value, validate
        from app.verify.sympy_verifier import equivalent

        spec = parse_spec(self.diagram)
        errs = validate(spec)
        if errs:
            raise ValueError(f"item {self.id}: invalid diagram: {errs}")
        tv = true_value(spec, self.variable)
        if tv is not None and not equivalent(f"{tv:g}", self.answer):
            raise ValueError(f"item {self.id}: diagram gives {self.variable} = {tv:g} but answer key says {self.answer}")
        return self

    def diagram_description(self) -> str | None:
        if self.diagram is None:
            return None
        from app.diagrams import describe, parse_spec
        return describe(parse_spec(self.diagram))


class StudentSafeItem(BaseModel):
    """What may be sent to the student portal — never the answer, solution or hints in advance."""
    id: str
    objective_id: str
    unit: str
    problem: str
    difficulty: int
    exam_style: bool
    lesson_ref: str | None = None
    has_diagram: bool = False

    @classmethod
    def from_item(cls, item: Item) -> "StudentSafeItem":
        return cls(**item.model_dump(include={"id", "objective_id", "unit", "problem", "difficulty", "exam_style",
                                              "lesson_ref"}),
                   has_diagram=item.diagram is not None)
