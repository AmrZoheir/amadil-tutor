"""Spec -> standalone SVG. Plain, high-contrast, phone-friendly; no external assets."""
from __future__ import annotations

import math
from html import escape

from app.diagrams.geometry import polar, quadrant_bisector_deg
from app.diagrams.spec import CoordinateGrid, NumberLine, ParallelTransversal, PieChart, Triangle

INK = "#1c1c1a"
ACCENT = "#0f766e"
MUTED = "#9a9a92"
FONT = "font-family='system-ui, sans-serif'"
PIE_COLORS = ["#0f766e", "#d97706", "#2563eb", "#9333ea", "#dc2626", "#65a30d", "#0891b2", "#db2777"]


def _svg(w: int, h: int, body: list[str], title: str) -> str:
    return (f"<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 {w} {h}' width='{w}' height='{h}' "
            f"role='img' aria-label='{escape(title, quote=True)}'><title>{escape(title)}</title>"
            f"<rect width='100%' height='100%' fill='white'/>{''.join(body)}</svg>")


def _text(x: float, y: float, s: str, size: int = 15, color: str = INK, anchor: str = "middle",
          weight: str = "normal") -> str:
    common = (f"x='{x:.1f}' y='{y:.1f}' {FONT} font-size='{size}' text-anchor='{anchor}' "
              f"dominant-baseline='middle' font-weight='{weight}'")
    # white halo drawn as its own layer (paint-order is not supported by every renderer)
    return (f"<text {common} fill='white' stroke='white' stroke-width='4' stroke-linejoin='round'>{escape(s)}</text>"
            f"<text {common} fill='{color}'>{escape(s)}</text>")


def _arc(cx: float, cy: float, r: float, start_deg: float, end_deg: float, color: str = ACCENT) -> str:
    x1, y1 = polar(cx, cy, r, start_deg)
    x2, y2 = polar(cx, cy, r, end_deg)
    large = 1 if (end_deg - start_deg) % 360 > 180 else 0
    return (f"<path d='M{x1:.1f} {y1:.1f} A{r} {r} 0 {large} 0 {x2:.1f} {y2:.1f}' fill='none' "
            f"stroke='{color}' stroke-width='1.6'/>")


_QUADRANT_RANGE = {
    "top_right": lambda a: (0, a),
    "top_left": lambda a: (a, 180),
    "bottom_left": lambda a: (180, 180 + a),
    "bottom_right": lambda a: (180 + a, 360),
}


def _line(x1, y1, x2, y2, color=INK, width=2.0, dash: str | None = None) -> str:
    d = f" stroke-dasharray='{dash}'" if dash else ""
    return (f"<line x1='{x1:.1f}' y1='{y1:.1f}' x2='{x2:.1f}' y2='{y2:.1f}' stroke='{color}' "
            f"stroke-width='{width}' stroke-linecap='round'{d}/>")


def render_svg(spec, title: str = "diagram") -> str:
    if isinstance(spec, ParallelTransversal):
        return _parallel(spec, title)
    if isinstance(spec, Triangle):
        return _triangle(spec, title)
    if isinstance(spec, NumberLine):
        return _number_line(spec, title)
    if isinstance(spec, CoordinateGrid):
        return _grid(spec, title)
    if isinstance(spec, PieChart):
        return _pie(spec, title)
    raise TypeError(f"unsupported diagram {type(spec).__name__}")


def _parallel(spec: ParallelTransversal, title: str) -> str:
    w, h = 380, 250
    ys = (85.0, 175.0)
    a = spec.angle_top_right
    dx = (ys[1] - ys[0]) / math.tan(math.radians(a))  # horizontal shift from line 1 to line 2
    x1 = w / 2 + dx / 2
    xs = (x1, x1 - dx)
    body = []
    for i, y in enumerate(ys):
        body.append(_line(20, y, w - 50, y))
        # parallel marks
        mx = 70
        body.append(f"<path d='M{mx} {y - 6} L{mx + 9} {y} L{mx} {y + 6}' fill='none' stroke='{INK}' "
                    f"stroke-width='1.8'/>")
        body.append(_text(w - 32, y, spec.line_names[i], 15, INK, "middle", "bold"))
    ext = 60
    ux, uy = math.cos(math.radians(a)), -math.sin(math.radians(a))
    body.append(_line(xs[0] + ux * ext, ys[0] + uy * ext, xs[1] - ux * ext, ys[1] - uy * ext, ACCENT, 2.2))
    for lab in spec.labels:
        cx, cy = xs[lab.line - 1], ys[lab.line - 1]
        s, e = _QUADRANT_RANGE[lab.position](a)
        body.append(_arc(cx, cy, 15, s, e))
        tx, ty = polar(cx, cy, 32, quadrant_bisector_deg(a, lab.position))
        body.append(_text(tx, ty, lab.text, 15, INK, "middle", "bold"))
    return _svg(w, h, body, title)


def _triangle(spec: Triangle, title: str) -> str:
    w, h = 380, 280
    A_, B_, C_ = (a.value for a in spec.angles)
    base = 1.0
    ac = base * math.sin(math.radians(B_)) / math.sin(math.radians(C_))
    pts = [(0.0, 0.0), (base, 0.0), (ac * math.cos(math.radians(A_)), ac * math.sin(math.radians(A_)))]
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    span = max(max(xs) - min(xs), max(ys) - min(ys))
    scale = 240 / span
    ox = (w - (max(xs) - min(xs)) * scale) / 2 - min(xs) * scale
    oy = h - 45
    P = [(ox + x * scale, oy - y * scale) for x, y in pts]
    gx, gy = sum(p[0] for p in P) / 3, sum(p[1] for p in P) / 3
    body = [f"<polygon points='{' '.join(f'{x:.1f},{y:.1f}' for x, y in P)}' fill='#eef6f5' stroke='{INK}' "
            f"stroke-width='2'/>"]
    for (x, y), name, ang in zip(P, spec.vertices, spec.angles):
        vx, vy = x - gx, y - gy
        n = math.hypot(vx, vy) or 1
        body.append(_text(x + vx / n * 18, y + vy / n * 18, name, 16, INK, "middle", "bold"))
        if ang.label:
            body.append(_text(x - vx / n * 30, y - vy / n * 30, ang.label, 14, ACCENT, "middle", "bold"))
    idx = {n: i for i, n in enumerate(spec.vertices)}
    for side, lab in spec.side_labels.items():
        (x1, y1), (x2, y2) = P[idx[side[0]]], P[idx[side[1]]]
        mx, my = (x1 + x2) / 2, (y1 + y2) / 2
        vx, vy = mx - gx, my - gy
        n = math.hypot(vx, vy) or 1
        body.append(_text(mx + vx / n * 16, my + vy / n * 16, lab, 13, INK))
    return _svg(w, h, body, title)


def _number_line(spec: NumberLine, title: str) -> str:
    w, h = 420, 110
    left, right, y = 30, w - 30, 60
    sx = (right - left) / (spec.max - spec.min)
    X = lambda v: left + (v - spec.min) * sx  # noqa: E731
    body = [_line(left - 10, y, right + 10, y),
            f"<path d='M{right + 10} {y} l-8 -5 v10 z' fill='{INK}'/>",
            f"<path d='M{left - 10} {y} l8 -5 v10 z' fill='{INK}'/>"]
    v = spec.min
    while v <= spec.max + 1e-9:
        body += [_line(X(v), y - 6, X(v), y + 6, INK, 1.5), _text(X(v), y + 20, f"{v:g}", 12, MUTED)]
        v += spec.step
    for p in spec.points:
        body.append(f"<circle cx='{X(p.value):.1f}' cy='{y}' r='5' fill='{ACCENT}'/>")
        body.append(_text(X(p.value), y - 18, p.label, 14, ACCENT, "middle", "bold"))
    return _svg(w, h, body, title)


def _grid(spec: CoordinateGrid, title: str) -> str:
    cell = 26
    nx, ny = spec.xmax - spec.xmin, spec.ymax - spec.ymin
    pad = 24
    w, h = nx * cell + 2 * pad, ny * cell + 2 * pad
    X = lambda x: pad + (x - spec.xmin) * cell  # noqa: E731
    Y = lambda y: pad + (spec.ymax - y) * cell  # noqa: E731
    body = []
    for i in range(spec.xmin, spec.xmax + 1):
        body.append(_line(X(i), Y(spec.ymin), X(i), Y(spec.ymax), "#e4e4de", 1))
    for j in range(spec.ymin, spec.ymax + 1):
        body.append(_line(X(spec.xmin), Y(j), X(spec.xmax), Y(j), "#e4e4de", 1))
    if spec.xmin <= 0 <= spec.xmax:
        body.append(_line(X(0), Y(spec.ymin), X(0), Y(spec.ymax), INK, 1.6))
    if spec.ymin <= 0 <= spec.ymax:
        body.append(_line(X(spec.xmin), Y(0), X(spec.xmax), Y(0), INK, 1.6))
    for i in range(spec.xmin, spec.xmax + 1):
        if i and spec.ymin <= 0 <= spec.ymax:
            body.append(_text(X(i), Y(0) + 12, str(i), 10, MUTED))
    for j in range(spec.ymin, spec.ymax + 1):
        if j and spec.xmin <= 0 <= spec.xmax:
            body.append(_text(X(0) - 10, Y(j), str(j), 10, MUTED))
    pts = {p.label: p for p in spec.points}
    for a, b in spec.segments:
        body.append(_line(X(pts[a].x), Y(pts[a].y), X(pts[b].x), Y(pts[b].y), ACCENT, 2))
    for p in spec.points:
        body.append(f"<circle cx='{X(p.x):.1f}' cy='{Y(p.y):.1f}' r='4.5' fill='{ACCENT}'/>")
        lab = f"{p.label}({p.x:g}, {p.y:g})" if p.show_coords else p.label
        body.append(_text(X(p.x) + 8, Y(p.y) - 10, lab, 12, INK, "start", "bold"))
    return _svg(w, h, body, title)


def _pie(spec: PieChart, title: str) -> str:
    w, h = 400, 260
    cx, cy, r = 130, 135, 100
    total = sum(s.value for s in spec.sectors)
    body = []
    if spec.title:
        body.append(_text(w / 2, 18, spec.title, 14, INK, "middle", "bold"))
    start = 90.0
    for i, s in enumerate(spec.sectors):
        sweep = 360 * s.value / total
        color = PIE_COLORS[i % len(PIE_COLORS)]
        if math.isclose(sweep, 360):
            body.append(f"<circle cx='{cx}' cy='{cy}' r='{r}' fill='{color}'/>")
        else:
            x1, y1 = polar(cx, cy, r, start)
            x2, y2 = polar(cx, cy, r, start - sweep)
            large = 1 if sweep > 180 else 0
            body.append(f"<path d='M{cx} {cy} L{x1:.1f} {y1:.1f} A{r} {r} 0 {large} 1 {x2:.1f} {y2:.1f} Z' "
                        f"fill='{color}' stroke='white' stroke-width='2'/>")
        ly = 50 + i * 24
        pct = f" — {round(100 * s.value / total)}%" if spec.show_percent else ""
        body.append(f"<rect x='255' y='{ly - 7}' width='14' height='14' rx='3' fill='{color}'/>")
        body.append(_text(276, ly, f"{s.label}{pct}", 13, INK, "start"))
        start -= sweep
    return _svg(w, h, body, title)
