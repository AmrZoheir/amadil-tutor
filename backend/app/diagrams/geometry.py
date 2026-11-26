"""Pure geometry shared by rendering, description and validation."""
from __future__ import annotations

import math
import re

from app.diagrams.spec import ParallelTransversal, Quadrant


def quadrant_angle(spec: ParallelTransversal, position: Quadrant) -> float:
    """True measure of the angle in a quadrant at either intersection (corresponding angles are equal)."""
    a = spec.angle_top_right
    return {"top_right": a, "bottom_left": a, "top_left": 180 - a, "bottom_right": 180 - a}[position]


def quadrant_bisector_deg(a: float, position: Quadrant) -> float:
    """Direction (degrees, counter-clockwise from +x) pointing into the middle of the quadrant."""
    return {
        "top_right": a / 2,
        "top_left": (a + 180) / 2,
        "bottom_left": 180 + a / 2,
        "bottom_right": (180 + a + 360) / 2,
    }[position]


def parse_number(text: str | None) -> float | None:
    if text is None:
        return None
    m = re.fullmatch(r"\s*(-?\d+(?:\.\d+)?)\s*(°|cm|m|mm)?\s*", text)
    return float(m.group(1)) if m else None


def is_symbol(text: str | None) -> bool:
    return bool(text) and re.fullmatch(r"[a-zA-Z]", text.strip()) is not None


def polar(cx: float, cy: float, r: float, deg: float) -> tuple[float, float]:
    """SVG coordinates (y grows downward) of a point at angle `deg` (maths convention) and radius r."""
    t = math.radians(deg)
    return cx + r * math.cos(t), cy - r * math.sin(t)
