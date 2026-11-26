"""Geometric consistency checks. A diagram that contradicts itself never reaches a student."""
from __future__ import annotations

import math

from app.diagrams.geometry import is_symbol, parse_number, quadrant_angle
from app.diagrams.spec import CoordinateGrid, NumberLine, ParallelTransversal, PieChart, Triangle

TOL = 1e-6


def validate(spec) -> list[str]:
    errs: list[str] = []
    if isinstance(spec, ParallelTransversal):
        seen = set()
        for lab in spec.labels:
            key = (lab.line, lab.position)
            if key in seen:
                errs.append(f"duplicate label at line {lab.line} {lab.position}")
            seen.add(key)
            n = parse_number(lab.text)
            truth = quadrant_angle(spec, lab.position)
            if n is not None and abs(n - truth) > TOL:
                errs.append(f"label {lab.text} at line {lab.line} {lab.position} should be {truth:g}°")
            if n is None and not is_symbol(lab.text):
                errs.append(f"label {lab.text!r} must be a number or a single symbol")
    elif isinstance(spec, Triangle):
        total = sum(a.value for a in spec.angles)
        if abs(total - 180) > TOL:
            errs.append(f"triangle angles sum to {total:g}, not 180")
        if any(a.value <= 0 for a in spec.angles):
            errs.append("triangle angles must be positive")
        for a in spec.angles:
            n = parse_number(a.label)
            if n is not None and abs(n - a.value) > TOL:
                errs.append(f"angle label {a.label} does not match true value {a.value:g}")
        names = set(spec.vertices)
        for side in spec.side_labels:
            if len(side) != 2 or not set(side) <= names:
                errs.append(f"unknown side {side}")
    elif isinstance(spec, NumberLine):
        if spec.min >= spec.max or spec.step <= 0:
            errs.append("number line range/step invalid")
        for p in spec.points:
            if not spec.min <= p.value <= spec.max:
                errs.append(f"point {p.label} outside the line")
    elif isinstance(spec, CoordinateGrid):
        labels = {p.label for p in spec.points}
        for p in spec.points:
            if not (spec.xmin <= p.x <= spec.xmax and spec.ymin <= p.y <= spec.ymax):
                errs.append(f"point {p.label} outside the grid")
        for a, b in spec.segments:
            if a not in labels or b not in labels:
                errs.append(f"segment {a}{b} uses unknown points")
    elif isinstance(spec, PieChart):
        if not spec.sectors:
            errs.append("pie chart needs sectors")
    return errs


def true_value(spec, symbol: str) -> float | None:
    """The value the figure forces for an unknown label (e.g. 'x'), or None if the figure doesn't determine it."""
    if isinstance(spec, ParallelTransversal):
        for lab in spec.labels:
            if lab.text.strip() == symbol:
                return quadrant_angle(spec, lab.position)
    if isinstance(spec, Triangle):
        for a in spec.angles:
            if a.label and a.label.strip() == symbol:
                return a.value
    if isinstance(spec, NumberLine):
        for p in spec.points:
            if p.label == symbol:
                return p.value
    if isinstance(spec, PieChart):
        total = sum(s.value for s in spec.sectors)
        for s in spec.sectors:
            if s.label == symbol:
                return round(360 * s.value / total, 6)  # the sector's angle
    return None


def angle_close(a: float, b: float) -> bool:
    return math.isclose(a, b, abs_tol=1e-6)
