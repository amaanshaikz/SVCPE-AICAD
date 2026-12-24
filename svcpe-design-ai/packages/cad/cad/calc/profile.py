"""Drain designed along its length from survey levels: flow build-up, reaches, bed (invert) levels, outfall.

Method
1. Stations: the surveyed ground levels, plus points where inflows join, crossings sit or reaches are fixed to
   break (levels interpolated). Distances are measured from the head (upstream end) in the direction of flow.
2. Flow at any point: Q = C i A / 360, where A grows from the head: the catchment enters evenly along the length
   or at the head, plus point inflows (side drains) where they join. A reach carries the flow at its lower end.
3. Width by reach: the width a section needs for the flow at each station (smallest clear width x wall height),
   never narrower downstream; stretches of the same width form a reach; reaches shorter than the minimum are
   merged into the next (wider) one. Each reach's width is then chosen again at its own bed gradient for the flow
   at its lower end, until stable.
4. Bed gradient of a reach: the ground gradient over the reach, but never flatter than the minimum bed gradient.
5. Wall height varies along a reach: at every point at least the normal depth for the flow there plus the
   freeboard, and not less than the shallowest wall allowed. The bed is the highest uniform-gradient line that
   gives this everywhere (least excavation); it may drop where a reach starts and never rises.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

from .hydraulics import RectSize, check_rect, normal_depth_rect, rational_q, rect_flow, size_rect


class ProfileError(ValueError):
    pass


@dataclass
class Station:
    x: float                   # distance from the head along the flow, m
    ch: float                  # chainage as surveyed
    gl: float                  # ground level
    top: float = 0.0           # wall top level
    bed: float = 0.0           # bed level (at the end of the reach arriving here)
    bed_ds: float | None = None  # bed level just downstream, where a reach starts with a drop
    labels: list[str] = field(default_factory=list)
    surveyed: bool = True

    def bed_out(self) -> float:
        return self.bed if self.bed_ds is None else self.bed_ds


@dataclass
class Reach:
    i0: int
    i1: int
    size: RectSize | None = None   # width choice at the lower end (b; y_n, wall_h of the rounded section)
    s: float = 0.0             # bed gradient
    s_ground: float = 0.0      # ground (wall top) gradient over the reach
    q: float = 0.0             # design flow at the lower end
    area_ha: float = 0.0
    y_end: float = 0.0         # normal depth at the lower end
    h_need_end: float = 0.0    # wall height needed at the lower end (depth + freeboard, or the shallowest wall)
    v: float = 0.0             # velocity at the design flow, lower end
    q_cap: float = 0.0         # capacity at the lower end with the actual wall height less the freeboard
    h_min: float = 0.0         # actual wall heights along the reach
    h_max: float = 0.0
    h_avg: float = 0.0
    x_hmax: float = 0.0

    @property
    def b(self) -> float:
        return self.size.b


@dataclass
class Flow:
    """Catchment build-up along the drain."""
    c: float
    i: float
    total_ha: float
    spread: str                          # "along_length" | "at_head"
    inflows: list[tuple[float, float]]   # (x from the head, area ha)
    length: float

    def area_before(self, x: float) -> float:
        """Area whose runoff passes the point just upstream of x (point inflows exactly at x join below it)."""
        a_points = sum(a for _, a in self.inflows)
        base = self.total_ha - a_points
        a = base if self.spread == "at_head" else base * min(max(x / self.length, 0.0), 1.0)
        return a + sum(a for xk, a in self.inflows if xk < x - 1e-9 or (xk <= 1e-9 and x > 0))

    def q_before(self, x: float) -> float:
        return rational_q(self.c, self.i, self.area_before(x))

    def q_after(self, x: float) -> float:
        """Flow just downstream of x (point inflows at x included)."""
        return rational_q(self.c, self.i, self.area_before(x) + sum(a for xk, a in self.inflows if abs(xk - x) <= 1e-9 and x > 0))


def interp(xs: list[float], ys: list[float], x: float) -> float:
    for k in range(len(xs) - 1):
        if xs[k] - 1e-9 <= x <= xs[k + 1] + 1e-9:
            t = 0.0 if xs[k + 1] == xs[k] else (x - xs[k]) / (xs[k + 1] - xs[k])
            return ys[k] + t * (ys[k + 1] - ys[k])
    raise ProfileError(f"{x:g} is outside the survey")


def build_stations(levels: list[tuple[float, float, str]], increasing: bool, top_above_gl: float,
                   extra: list[tuple[float, str]]) -> list[Station]:
    """levels: (chainage, ground level, remark). extra: (chainage, label) points to add or label."""
    pts = sorted(levels, key=lambda r: r[0])
    chs = [p[0] for p in pts]
    if len(set(chs)) != len(chs):
        dup = sorted({c for c in chs if chs.count(c) > 1})
        raise ProfileError("the survey repeats chainage " + ", ".join(f"{c:g}" for c in dup[:5]))
    lo, hi = chs[0], chs[-1]
    st = [Station(x=0, ch=c, gl=g, labels=[r] if r else []) for c, g, r in pts]
    for ch, label in extra:
        if not lo - 1e-6 <= ch <= hi + 1e-6:
            raise ProfileError(f"chainage {ch:g} ({label}) is outside the survey ({lo:g} to {hi:g})")
        hit = next((s for s in st if abs(s.ch - ch) < 0.01), None)
        if hit:
            hit.labels.append(label)
        else:
            st.append(Station(x=0, ch=ch, gl=interp(chs, [p[1] for p in pts], ch), labels=[label], surveyed=False))
    st.sort(key=lambda s: s.ch if increasing else -s.ch)
    for s in st:
        s.x = (s.ch - lo) if increasing else (hi - s.ch)
        s.top = s.gl + top_above_gl
    return st


def x_of(ch: float, lo: float, hi: float, increasing: bool) -> float:
    return (ch - lo) if increasing else (hi - ch)


@dataclass
class Sizing:
    n: float
    fb: float
    b_min: float
    b_max: float
    h_max: float | None
    step: float
    fixed_b: float | None = None
    h_wall_min: float = 0.0    # shallowest wall allowed

    def width(self, q: float, s: float, b_lo: float) -> RectSize | None:
        """Width for flow q: the smallest clear width x wall height (rounded), not narrower than b_lo."""
        if self.fixed_b:
            return check_rect(q, self.fixed_b, s, self.n, self.fb, None, self.step)
        return size_rect(q, s, self.n, self.fb, max(self.b_min, b_lo), self.b_max, self.h_max, self.step,
                         self.h_wall_min)

    def need(self, q: float, b: float, s: float) -> tuple[float, float]:
        """(wall height needed, normal depth) for flow q in width b at gradient s."""
        y = normal_depth_rect(q, b, s, self.n) if q > 1e-12 else 0.0
        return max(y + self.fb, self.h_wall_min), y


def _gradient(st: list[Station], i0: int, i1: int, s_min: float) -> tuple[float, float]:
    run = st[i1].x - st[i0].x
    g = (st[i0].top - st[i1].top) / run if run > 0 else 0.0
    return max(s_min, g), g


def _merge_equal(rs: list[Reach]) -> list[Reach]:
    out: list[Reach] = []
    for r in rs:
        if out and abs(out[-1].size.b - r.size.b) < 1e-9:
            out[-1] = Reach(i0=out[-1].i0, i1=r.i1, size=r.size)
        else:
            out.append(r)
    return out


def _merge_short(rs: list[Reach], st: list[Station], min_len: float) -> list[Reach]:
    rs = list(rs)
    while len(rs) > 1:
        k = next((k for k, r in enumerate(rs) if st[r.i1].x - st[r.i0].x < min_len - 1e-9), None)
        if k is None:
            break
        if k < len(rs) - 1:      # into the next reach downstream, which is wider
            rs[k + 1] = Reach(i0=rs[k].i0, i1=rs[k + 1].i1, size=rs[k + 1].size)
        else:                    # the last reach: the one above takes its (wider) section
            rs[k - 1] = Reach(i0=rs[k - 1].i0, i1=rs[k].i1, size=rs[k].size)
        del rs[k]
    return rs


def plan_reaches(st: list[Station], flow: Flow, sz: Sizing, s_min: float, min_len: float,
                 breaks: list[int] | None) -> tuple[list[Reach], int]:
    """Divide the drain into reaches and choose each reach's width. Returns (reaches, passes).
    Raises ProfileError if a reach cannot be sized within the limits."""
    last = len(st) - 1
    s_all, _ = _gradient(st, 0, last, s_min)
    bounds = [0] + sorted(set(breaks)) + [last] if breaks else list(range(last + 1))

    def sized(pairs: list[tuple[int, int]], slope_of) -> list[Reach]:
        out, b_lo = [], 0.0
        for i0, i1 in pairs:
            q = flow.q_before(st[i1].x)
            s = slope_of(i0, i1)
            r = sz.width(q, s, b_lo)
            if r is None:
                raise ProfileError(
                    f"no section within the limits carries {q * 1000:.1f} l/s at 1 in {1 / s:.0f} "
                    f"(ch {st[i0].ch:g} to {st[i1].ch:g})")
            out.append(Reach(i0=i0, i1=i1, size=r))
            b_lo = r.b
        return out

    def key(rs):
        return [(r.i0, r.i1, round(r.size.b, 6)) for r in rs]

    reaches = sized(list(zip(bounds[:-1], bounds[1:])), lambda a, b: s_all)
    reaches = _merge_equal(reaches)
    if not breaks:
        reaches = _merge_short(reaches, st, min_len)
    passes = 1
    for passes in range(2, 8):
        new = sized([(r.i0, r.i1) for r in reaches], lambda a, b: _gradient(st, a, b, s_min)[0])
        if not breaks:
            new = _merge_short(_merge_equal(new), st, min_len)
        same = key(new) == key(reaches)
        reaches = new
        if same:
            break
    reaches = sized([(r.i0, r.i1) for r in reaches], lambda a, b: _gradient(st, a, b, s_min)[0])
    for r in reaches:
        r.s, r.s_ground = _gradient(st, r.i0, r.i1, s_min)
        r.q = flow.q_before(st[r.i1].x)
        r.area_ha = flow.area_before(st[r.i1].x)
    return reaches, passes


def _samples(st: list[Station], i0: int, i1: int, every: float = 5.0) -> list[tuple[float, float, int | None]]:
    """(x, wall top, station index or None) along a reach: the stations and points between them at most `every` m apart."""
    out = []
    for i in range(i0, i1):
        a, b = st[i], st[i + 1]
        out.append((a.x, a.top, i))
        n = int((b.x - a.x) // every)
        for j in range(1, n + 1):
            x = a.x + (b.x - a.x) * j / (n + 1)
            out.append((x, a.top + (b.top - a.top) * (x - a.x) / (b.x - a.x), None))
    out.append((st[i1].x, st[i1].top, i1))
    return out


def _mm_down(v: float) -> float:
    """Level rounded down to the millimetre (never less wall than needed)."""
    return math.floor(v * 1000 + 1e-6) / 1000


def set_bed_levels(st: list[Station], reaches: list[Reach], flow: Flow, sz: Sizing) -> None:
    """Highest bed per reach (uniform gradient) giving every point the wall height its flow needs; never rising
    downstream. Fills bed levels, wall heights and each reach's lower-end hydraulics."""
    prev_end: float | None = None
    for k, r in enumerate(reaches):
        x0, x1, s, b = st[r.i0].x, st[r.i1].x, r.s, r.b
        cons = []
        for x, top, i in _samples(st, r.i0, r.i1):
            q = flow.q_before(x) if i == r.i1 else flow.q_after(x)
            cons.append(top - sz.need(q, b, s)[0] + s * (x - x0))
        inv0 = _mm_down(min(cons))
        if prev_end is not None:
            if inv0 >= prev_end:
                inv0 = prev_end
            else:
                st[r.i0].bed_ds = inv0
        for i in range(r.i0, r.i1 + 1):
            if i == r.i0 and k > 0:
                continue                          # keeps the upstream reach's end level (and bed_ds if dropped)
            st[i].bed = _mm_down(inv0 - s * (st[i].x - x0))
        prev_end = st[r.i1].bed
        # actual wall heights along the reach (linear between stations: the trapezoid mean is exact)
        hs = [(st[i].x, st[i].top - (st[i].bed_out() if i == r.i0 else st[i].bed)) for i in range(r.i0, r.i1 + 1)]
        run = x1 - x0
        area = sum((hs[j + 1][0] - hs[j][0]) * (hs[j + 1][1] + hs[j][1]) / 2 for j in range(len(hs) - 1))
        r.h_avg = area / run if run > 0 else hs[0][1]
        r.h_min = min(v for _, v in hs)
        r.h_max, r.x_hmax = max((v, x) for x, v in hs)
        # lower end: the design point of the reach
        r.h_need_end, r.y_end = sz.need(r.q, b, s)
        r.v = r.q / (b * r.y_end) if r.y_end > 0 else 0.0
        r.q_cap = rect_flow(b, max(hs[-1][1] - sz.fb, 1e-6), s, sz.n)[4]
