"""Road finished levels from survey levels.

Method: the finished road level is the lowest profile that is at least the minimum raise above the existing level
everywhere and whose gradient never exceeds the maximum allowed: where the existing road changes grade faster than
that, it is raised just enough to stay within it. Engineer caps (house plinths, gates, a bridge deck) are checked:
a cap below the profile is reported, never silently cut. Earthwork comes from the formation against the existing
level, station by station (trapezoid between stations).
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field


class RoadProfileError(ValueError):
    pass


@dataclass
class RoadPoint:
    ch: float
    existing: float
    finished: float = 0.0
    labels: list[str] = field(default_factory=list)
    surveyed: bool = True
    cap: float | None = None          # maximum finished level here (engineer), if any


def _interp(xs, ys, x):
    for k in range(len(xs) - 1):
        if xs[k] - 1e-9 <= x <= xs[k + 1] + 1e-9:
            t = 0.0 if xs[k + 1] == xs[k] else (x - xs[k]) / (xs[k + 1] - xs[k])
            return ys[k] + t * (ys[k + 1] - ys[k])
    raise RoadProfileError(f"chainage {x:g} is outside the survey")


def stations(levels: list[tuple[float, float, str]], caps: list[tuple[float, float, str]],
             extra: list[tuple[float, str]] = ()) -> list[RoadPoint]:
    pts = sorted(levels)
    chs = [p[0] for p in pts]
    if len(set(chs)) != len(chs):
        raise RoadProfileError("the survey repeats a chainage")
    out = [RoadPoint(ch=c, existing=g, labels=[r] if r else []) for c, g, r in pts]
    for ch, label in [(c, lb) for c, _, lb in caps] + list(extra):
        if not chs[0] - 1e-6 <= ch <= chs[-1] + 1e-6:
            raise RoadProfileError(f"chainage {ch:g} ({label or 'point'}) is outside the survey ({chs[0]:g} to {chs[-1]:g})")
        if not any(abs(p.ch - ch) < 0.01 for p in out):
            out.append(RoadPoint(ch=ch, existing=_interp(chs, [p[1] for p in pts], ch), surveyed=False))
    out.sort(key=lambda p: p.ch)
    for ch, cap, label in caps:
        p = next(p for p in out if abs(p.ch - ch) < 0.01)
        p.cap = cap if p.cap is None else min(p.cap, cap)
        if label:
            p.labels.append(label)
    for ch, label in extra:
        p = next(p for p in out if abs(p.ch - ch) < 0.01)
        if label and label not in p.labels:
            p.labels.append(label)
    return out


def _mm_up(v: float) -> float:
    return math.ceil(v * 1000 - 1e-6) / 1000


def finished_levels(pts: list[RoadPoint], min_raise: float, max_grade: float) -> list[str]:
    """Fill p.finished. Returns problems (caps the profile cannot stay under), empty when all is well."""
    fl = [p.existing + min_raise for p in pts]
    for i in range(1, len(pts)):                       # forward: do not fall faster than the maximum gradient
        fl[i] = max(fl[i], fl[i - 1] - max_grade * (pts[i].ch - pts[i - 1].ch))
    for i in range(len(pts) - 2, -1, -1):              # backward: do not rise faster either
        fl[i] = max(fl[i], fl[i + 1] - max_grade * (pts[i + 1].ch - pts[i].ch))
    problems = []
    for p, f in zip(pts, fl):
        p.finished = _mm_up(f)
        if p.cap is not None and p.finished > p.cap + 1e-6:
            problems.append(f"Ch {p.ch:g}: finished level {p.finished:.3f} m is {p.finished - p.cap:.3f} m above the maximum "
                            f"{p.cap:.3f} m" + (f" ({'; '.join(p.labels)})" if p.labels else ""))
    return problems


def grades(pts: list[RoadPoint]) -> list[float]:
    """Gradient of each segment (rise positive), finished level."""
    return [(b.finished - a.finished) / (b.ch - a.ch) for a, b in zip(pts, pts[1:])]


@dataclass
class Earthwork:
    cut_cum: float          # existing material removed down to formation (box cutting) or milling
    fill_cum: float         # filling from existing up to formation (or profile correction)
    max_cut_m: float
    max_fill_m: float


def earthwork(pts: list[RoadPoint], depth_below_finished: float, width: float) -> Earthwork:
    """depth_below_finished: finished level down to the formation (the pavement layers' thickness)."""
    cut = [max(0.0, p.existing - (p.finished - depth_below_finished)) for p in pts]
    fill = [max(0.0, (p.finished - depth_below_finished) - p.existing) for p in pts]

    def vol(d):
        return sum((d[i] + d[i + 1]) / 2 * (pts[i + 1].ch - pts[i].ch) * width for i in range(len(pts) - 1))
    return Earthwork(cut_cum=vol(cut), fill_cum=vol(fill), max_cut_m=max(cut), max_fill_m=max(fill))
