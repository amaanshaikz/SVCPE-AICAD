"""A longitudinal section (L-section) drawn from data: level lines over chainage, a band of values per station
under the datum, span rows (gradient, section) and markers. Used by the road profile and road-with-drain sheets."""
from __future__ import annotations

import math
from dataclasses import dataclass, field

NICE = (1, 2, 2.5, 5, 10, 20, 25, 50, 100, 200, 250, 500)


@dataclass
class Line:
    name: str                         # label at the start of the line, e.g. "FINISHED ROAD LEVEL"
    levels: list[float | None]        # one per station (None: no point there)
    layer: str = "S-OUTLINE"
    dashed: bool = False


@dataclass
class Row:
    name: str                         # e.g. "EXISTING LEVEL (m)"
    values: list[str]                 # one per station, written rotated
    height: float = 4.4               # in text heights


@dataclass
class SpanRow:
    name: str                         # e.g. "GRADIENT"
    spans: list[tuple[float, float, str]]   # (from chainage, to chainage, text)
    height: float = 1.9


@dataclass
class Marker:
    ch: float
    text: str
    level: float | None = None        # arrow down to this level; None: on the top line


@dataclass
class LSection:
    chainages: list[float]            # increasing
    lines: list[Line]
    rows: list[Row]
    span_rows: list[SpanRow] = field(default_factory=list)
    markers: list[Marker] = field(default_factory=list)
    surveyed: list[bool] | None = None   # False: chainage shown in brackets (interpolated point)
    extra_low: float | None = None       # a level the datum must be below (e.g. an outfall)

    @property
    def length(self) -> float:
        return self.chainages[-1] - self.chainages[0]

    def levels(self) -> list[float]:
        return [v for ln in self.lines for v in ln.levels if v is not None] + ([self.extra_low] if self.extra_low is not None else [])


def exaggeration(sec: LSection, target: float = 0.30) -> float:
    lv = sec.levels()
    rng = max(max(lv) - min(lv) + 0.6, 0.5)
    want = target * max(sec.length, 1.0) / rng
    return max([n for n in NICE if n <= want] or [1])


def text_height(sec: LSection) -> float:
    return min(6.0, max(0.15, max(sec.length, 1.0) / 110))


def _ch(x: float) -> str:
    return f"{x:.0f}" if abs(x - round(x)) < 1e-6 else f"{x:.1f}"


def draw(d, sec: LSection, x0: float = 0.0, y0: float = 0.0) -> float:
    """Draw the section. Returns the vertical exaggeration used."""
    th = d.th
    E = exaggeration(sec)
    chs = sec.chainages
    lo = chs[0]
    low = min(sec.levels())
    datum = math.floor((low - 0.2) / 0.5) * 0.5
    X = lambda ch: x0 + (ch - lo)
    Y = lambda lvl: y0 + (lvl - datum) * E
    right = X(chs[-1])
    th_v = th * 0.62

    # band
    lab_w = th * 17
    heights = [r.height for r in sec.rows] + [3.6] + [s.height for s in sec.span_rows]   # the chainage row after the values
    names = [r.name for r in sec.rows] + ["CHAINAGE (m)"] + [s.name for s in sec.span_rows]
    ys = [y0]
    for h in heights:
        ys.append(ys[-1] - h * th)
    for k, y in enumerate(ys):
        d.line((x0 - lab_w, y), (right + th, y), layer="A-TITLE" if k in (0, len(ys) - 1) else "S-OUTLINE")
    for x in (x0 - lab_w, right + th):
        d.line((x, ys[0]), (x, ys[-1]), layer="A-TITLE")
    d.line((x0, ys[0]), (x0, ys[-1]), layer="S-OUTLINE")
    for name, ya, yb in zip(names, ys[:-1], ys[1:]):
        d.text(x0 - lab_w + th * 0.5, (ya + yb) / 2, name, h=th * 0.62, align="MIDDLE_LEFT")
    d.text(x0 - lab_w + th * 0.5, ys[0] + th * 0.5, f"DATUM {datum:.3f}", h=th * 0.62, align="BOTTOM_LEFT")

    n_rows = len(sec.rows)
    keep = {0, len(chs) - 1} | {i for i, c in enumerate(chs) if any(abs(m.ch - c) < 0.01 for m in sec.markers)}
    last_x = -1e9
    top_line = sec.lines[0]
    for i, ch in enumerate(chs):
        x = X(ch)
        if i not in keep and x - last_x < th * 0.95:
            continue
        last_x = x
        tops = [ln.levels[i] for ln in sec.lines if ln.levels[i] is not None]
        d.line((x, ys[n_rows + 1]), (x, Y(max(tops)) if tops else y0), layer="A-GRID")
        for k, r in enumerate(sec.rows):
            d.text(x - 0.75 * th_v, (ys[k] + ys[k + 1]) / 2, r.values[i], h=th_v, align="MIDDLE_CENTER", rot=90)
        label = _ch(ch) if (sec.surveyed is None or sec.surveyed[i]) else f"({_ch(ch)})"
        d.text(x - 0.75 * th_v, (ys[n_rows] + ys[n_rows + 1]) / 2, label, h=th_v, align="MIDDLE_CENTER", rot=90)
    for k, sr in enumerate(sec.span_rows):
        ya, yb = ys[n_rows + 1 + k], ys[n_rows + 2 + k]
        for a, b, t in sr.spans:
            xa, xb = sorted((X(a), X(b)))
            d.line((xa, ya), (xa, yb), layer="S-OUTLINE")
            d.line((xb, ya), (xb, yb), layer="S-OUTLINE")
            d.fit_text((xa + xb) / 2, (ya + yb) / 2, t, max(xb - xa, th) * 0.95, ya - yb, h=th * 0.62)

    # level lines, each labelled near its start
    for k, ln in enumerate(sec.lines):
        pts = [(X(c), Y(v)) for c, v in zip(chs, ln.levels) if v is not None]
        if len(pts) >= 2:
            d.poly(pts, layer=ln.layer, closed=False, dashed=ln.dashed)
            d.text(pts[0][0] + th * 0.6, pts[0][1] + (th * 0.4 if k % 2 == 0 else -th * 0.4), ln.name, h=th * 0.55,
                   align="BOTTOM_LEFT" if k % 2 == 0 else "TOP_LEFT", layer=ln.layer)
    # markers
    for m in sec.markers:
        lvl = m.level
        if lvl is None:
            lvl = _interp(chs, top_line.levels, m.ch)
        x, ya = X(m.ch), Y(lvl) + th * 0.3
        d.line((x, ya + th * 3), (x, ya), layer="A-LEADER")
        d.poly([(x, ya), (x - th * 0.25, ya + th * 0.6), (x + th * 0.25, ya + th * 0.6)], layer="A-LEADER")
        d.text(x + th * 0.3, ya + th * 3, m.text.upper(), h=th * 0.5, align="TOP_LEFT")
    return E


def _interp(xs: list[float], ys: list[float | None], x: float) -> float:
    pts = [(a, b) for a, b in zip(xs, ys) if b is not None]
    for (a, va), (b, vb) in zip(pts, pts[1:]):
        if a - 1e-9 <= x <= b + 1e-9:
            return va + (vb - va) * (0 if b == a else (x - a) / (b - a))
    return pts[-1][1] if x > pts[-1][0] else pts[0][1]
