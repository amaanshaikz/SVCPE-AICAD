"""Open-channel hydraulics for storm-water drains. SI units throughout (m, m/s, m3/s).

- Design flow: rational method, Q = C i A / 360   (Q m3/s, i mm/hr, A hectares)
- Capacity:    Manning, V = (1/n) R^(2/3) S^(1/2), Q = V A
"""
from __future__ import annotations

import math
from dataclasses import dataclass


def rational_q(c: float, i_mm_hr: float, a_ha: float) -> float:
    return c * i_mm_hr * a_ha / 360.0


def rect_flow(b: float, y: float, s: float, n: float) -> tuple[float, float, float, float, float]:
    """Area, wetted perimeter, hydraulic radius, velocity, discharge for a rectangular channel flowing at depth y."""
    a = b * y
    p = b + 2 * y
    r = a / p
    v = (1.0 / n) * r ** (2.0 / 3.0) * math.sqrt(s)
    return a, p, r, v, v * a


def normal_depth_rect(q: float, b: float, s: float, n: float) -> float:
    """Depth at which a rectangular channel of width b carries q (bisection; discharge rises with depth)."""
    lo, hi = 0.0, 0.5
    while rect_flow(b, hi, s, n)[4] < q:
        hi *= 2
        if hi > 100:
            raise ValueError("flow too large for this width")
    for _ in range(80):
        mid = (lo + hi) / 2
        if rect_flow(b, mid, s, n)[4] < q:
            lo = mid
        else:
            hi = mid
    return hi


def ceil_step(x: float, step: float) -> float:
    return round(math.ceil(x / step - 1e-9) * step, 6)


@dataclass
class RectSize:
    b: float          # clear width, m
    y_n: float        # normal (flow) depth at the design flow, m
    wall_h: float     # wall height above the bed, m (flow depth + freeboard, rounded up)
    v: float          # velocity at the design flow, m/s
    q_cap: float      # capacity at wall height less freeboard, m3/s
    candidates: int   # sizes tried


def check_rect(q: float, b: float, s: float, n: float, fb: float, wall_h: float | None, step: float) -> RectSize:
    y = normal_depth_rect(q, b, s, n)
    h = wall_h if wall_h is not None else ceil_step(y + fb, step)
    a, _, _, _, _ = rect_flow(b, y, s, n)
    cap = rect_flow(b, max(h - fb, 1e-6), s, n)[4]
    return RectSize(b=b, y_n=y, wall_h=h, v=q / a, q_cap=cap, candidates=1)


def size_rect(q: float, s: float, n: float, fb: float, b_min: float, b_max: float, h_max: float | None,
              step: float, h_min: float = 0.0) -> RectSize | None:
    """Smallest rectangular section (clear width x wall height) that carries q with the freeboard.
    Widths are tried in `step` increments from b_min to b_max; ties go to the squarer section (easier to clean).
    h_min: walls at least this high (a drain's section never gets smaller downstream).
    Returns None when no width within the limits works."""
    best: RectSize | None = None
    tried = 0
    b = ceil_step(b_min, step)
    while b <= b_max + 1e-9:
        tried += 1
        r = check_rect(q, b, s, n, fb, None, step)
        if r.wall_h < h_min - 1e-9:
            r = check_rect(q, b, s, n, fb, h_min, step)
        if h_max is None or r.wall_h <= h_max + 1e-9:
            key = (round(r.b * r.wall_h, 6), abs(r.wall_h - r.b))
            if best is None or key < (round(best.b * best.wall_h, 6), abs(best.wall_h - best.b)):
                best = r
        b = round(b + step, 6)
    if best:
        best.candidates = tried
    return best
