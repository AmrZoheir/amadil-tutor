"""Deterministic text descriptions of diagrams.

These go into the RAG index and into the tutor's prompt, so the model 'sees' the figure without vision. They only
state what is printed on the figure — never hidden true values — so a description cannot leak an answer.
"""
from __future__ import annotations

from app.diagrams.geometry import parse_number
from app.diagrams.spec import CoordinateGrid, NumberLine, ParallelTransversal, PieChart, Triangle

_POS = {
    "top_right": "above the line, to the right of the transversal",
    "top_left": "above the line, to the left of the transversal",
    "bottom_left": "below the line, to the left of the transversal",
    "bottom_right": "below the line, to the right of the transversal",
}


def _fmt(v: float) -> str:
    return f"{v:g}"


def describe(spec) -> str:
    if isinstance(spec, ParallelTransversal):
        a, b = spec.line_names
        parts = [f"Two parallel straight lines {a} (top) and {b} (bottom) are cut by a transversal."]
        for lab in spec.labels:
            name = spec.line_names[lab.line - 1]
            parts.append(f"At the intersection with {name}, the angle {_POS[lab.position]} is labelled {lab.text}.")
        return " ".join(parts)
    if isinstance(spec, Triangle):
        v = spec.vertices
        parts = [f"Triangle {''.join(v)}."]
        for name, ang in zip(v, spec.angles):
            if ang.label:
                parts.append(f"The angle at {name} is labelled {ang.label}.")
        for side, lab in spec.side_labels.items():
            parts.append(f"Side {side} is labelled {lab}.")
        return " ".join(parts)
    if isinstance(spec, NumberLine):
        parts = [f"A number line from {_fmt(spec.min)} to {_fmt(spec.max)} in steps of {_fmt(spec.step)}."]
        for p in spec.points:
            where = f"at {_fmt(p.value)}" if p.show_value else "at an unmarked position"
            parts.append(f"Point {p.label} is {where}.")
        return " ".join(parts)
    if isinstance(spec, CoordinateGrid):
        parts = [f"A coordinate grid with x from {spec.xmin} to {spec.xmax} and y from {spec.ymin} to {spec.ymax}."]
        for p in spec.points:
            parts.append(f"Point {p.label}" + (f" is at ({_fmt(p.x)}, {_fmt(p.y)})." if p.show_coords
                                               else " is plotted without its coordinates written."))
        for s in spec.segments:
            parts.append(f"Segment {s[0]}{s[1]} is drawn.")
        return " ".join(parts)
    if isinstance(spec, PieChart):
        total = sum(s.value for s in spec.sectors)
        parts = [f"A pie chart{(' titled ' + spec.title) if spec.title else ''} with {len(spec.sectors)} sectors:"]
        parts.append("; ".join(
            f"{s.label} {round(100 * s.value / total):d}%" if spec.show_percent else s.label for s in spec.sectors
        ) + ".")
        return " ".join(parts)
    return "A diagram."


def numeric_labels(spec) -> list[float]:
    """Numbers printed on the figure (used by the leak check as 'given' values)."""
    vals: list[float] = []
    for lab in getattr(spec, "labels", []):
        n = parse_number(lab.text)
        if n is not None:
            vals.append(n)
    if isinstance(spec, Triangle):
        vals += [n for a in spec.angles if (n := parse_number(a.label)) is not None]
    return vals
