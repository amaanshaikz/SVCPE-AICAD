"""A drain designed by reaches from survey levels: longitudinal section (L-section) and the cross section of each
reach. Quantities per reach use the reach's average wall height (the walls vary along the length)."""
from __future__ import annotations

import math
from typing import Literal

from pydantic import BaseModel, Field

from ..core import Check, QtyRow, Sheet, Template
from .rect_drain import DrainParams, RectDrain


class ProfilePoint(BaseModel):
    chainage_m: float
    ground_level_m: float
    top_level_m: float
    bed_level_m: float = Field(description="Bed (top of base) level; at a reach change, the level of the reach arriving here")
    bed_level_ds_m: float | None = Field(None, description="Bed level just downstream where the next reach starts with a drop")
    label: str = ""
    surveyed: bool = True


class Crossing(BaseModel):
    chainage_m: float
    length_m: float = Field(gt=0, le=60)


class Inflow(BaseModel):
    chainage_m: float
    area_ha: float = Field(ge=0)
    label: str = ""


class ReachSection(BaseModel):
    label: str
    from_ch: float = Field(description="Upstream end (survey chainage)")
    to_ch: float = Field(description="Downstream end (survey chainage)")
    slope_one_in: float = Field(gt=0)
    q_design_m3s: float = Field(ge=0)
    flow_depth_m: float = Field(ge=0)
    velocity_m_s: float = Field(ge=0)
    wall_height_min_mm: float = Field(gt=0)
    wall_height_max_mm: float = Field(gt=0)
    section: DrainParams = Field(description="wall_height_mm = average over the reach (for quantities); length_m = reach length")


class DrainReachesParams(BaseModel):
    reaches: list[ReachSection] = Field(min_length=1)
    profile: list[ProfilePoint] = Field(min_length=2, description="In survey chainage order")
    flow: Literal["increasing", "decreasing"] = "increasing"
    outfall_bed_level_m: float | None = None
    outfall_hfl_m: float | None = None
    crossings: list[Crossing] = Field(default_factory=list)
    inflows: list[Inflow] = Field(default_factory=list)
    ground_label: str = Field("GROUND LEVEL", description="What the surveyed line is (e.g. ROAD EDGE LEVEL beside a road)")

    @property
    def length_m(self) -> float:
        return abs(self.profile[-1].chainage_m - self.profile[0].chainage_m)


NICE = (1, 2, 2.5, 5, 10, 20, 25, 50, 100, 200, 250, 500)


def _ch(x: float) -> str:
    return f"{x:.0f}" if abs(x - round(x)) < 1e-6 else f"{x:.1f}"


class DrainReaches(Template):
    id = "drain_reaches"
    title = "Drain by reaches with L-section"
    description = ("Rectangular drain designed along its length from survey levels: reaches with their own sections, "
                   "bed levels and gradients, outfall, and the longitudinal section.")
    Params = DrainReachesParams

    @classmethod
    def checks(cls, p: DrainReachesParams) -> list[Check]:
        out = []
        for k, r in enumerate(p.reaches, 1):
            for c in RectDrain.checks(r.section):
                out.append(c.model_copy(update={"param": f"reach{k}.{c.param}", "message": f"{r.label}: {c.message}"}))
        return out

    @classmethod
    def quantities(cls, p: DrainReachesParams) -> list[QtyRow]:
        rows: list[QtyRow] = []
        one = len(p.reaches) == 1
        for r in p.reaches:
            where = f"{r.label}, Ch {_ch(r.from_ch)}-{_ch(r.to_ch)}, avg wall {r.section.wall_height_mm / 1000:.3f} m"
            for q in RectDrain.quantities(r.section):
                note = q.note if one else (where + (f"; {q.note}" if q.note else ""))
                rows.append(q.model_copy(update={"note": note}))
        return rows

    @classmethod
    def summary(cls, p: DrainReachesParams) -> str:
        s0 = p.reaches[0].section
        parts = [f"{r.label} Ch {_ch(r.from_ch)}-{_ch(r.to_ch)}: {r.section.clear_width_mm / 1000:.2f} m x "
                 f"{r.wall_height_min_mm / 1000:.2f}-{r.wall_height_max_mm / 1000:.2f} m, 1 in {r.slope_one_in:.0f}" for r in p.reaches]
        s = (f"Drain {p.length_m:.0f} m in {len(p.reaches)} reach{'es' if len(p.reaches) > 1 else ''}: " + "; ".join(parts)
             + f". {s0.wall_name} {s0.wall_thickness_mm:g} thk; base " + " / ".join(f"{L.name} {L.thickness_mm:g}" for L in s0.base_layers))
        if s0.cover_slab or any(r.section.cover_slab for r in p.reaches):
            c = next(r.section.cover_slab for r in p.reaches if r.section.cover_slab)
            s += f"; {c.name} {c.thickness_mm:g}"
        return s

    @classmethod
    def heading(cls, p: DrainReachesParams) -> str:
        return f"LONGITUDINAL SECTION OF DRAIN - CH {_ch(p.profile[0].chainage_m)} TO {_ch(p.profile[-1].chainage_m)}"

    @classmethod
    def sheets(cls, p: DrainReachesParams) -> list[Sheet]:
        span = max(p.length_m, 1.0)
        th = min(6.0, max(0.15, span / 110))
        ex = cls.exaggeration(p)
        ow = max(r.section.overall_width_mm for r in p.reaches) / 1000
        return [
            Sheet(title="LONGITUDINAL SECTION", heading=cls.heading(p), text_height=th, dim_decimals=3,
                  draw=lambda d: cls.draw(d, p),
                  notes=["Levels in metres.", f"Vertical scale exaggerated {ex:g} times.",
                         "Bed level is the top of the base; wall height is from bed to wall top."]),
            Sheet(title="CROSS SECTIONS", heading="DRAIN CROSS SECTIONS (BY REACH)",
                  text_height=min(0.10, max(0.022, ow / 22)), dim_decimals=2,
                  draw=lambda d: cls.draw_sections(d, p),
                  notes=["Wall heights vary along each reach: see the longitudinal section for levels."]),
        ]

    @staticmethod
    def exaggeration(p: DrainReachesParams) -> float:
        lv = [q.top_level_m for q in p.profile] + [q.ground_level_m for q in p.profile] + [q.bed_level_m for q in p.profile]
        if p.outfall_bed_level_m is not None:
            lv.append(p.outfall_bed_level_m)
        rng = max(max(lv) - min(lv) + 0.6, 0.5)
        want = 0.30 * max(p.length_m, 1.0) / rng
        return max([n for n in NICE if n <= want] or [1])

    # ---- longitudinal section ----------------------------------------------------------------------------------
    @classmethod
    def draw(cls, d, p: DrainReachesParams, x0: float = 0.0, y0: float = 0.0) -> None:
        th = d.th
        pts = p.profile
        lo = pts[0].chainage_m
        E = cls.exaggeration(p)
        base_t = sum(L.thickness_mm for L in p.reaches[0].section.base_layers) / 1000
        low = min(min(q.bed_level_m, q.bed_level_ds_m if q.bed_level_ds_m is not None else 1e9) for q in pts) - base_t
        if p.outfall_bed_level_m is not None:
            low = min(low, p.outfall_bed_level_m)
        datum = math.floor((low - 0.2) / 0.5) * 0.5
        X = lambda ch: x0 + (ch - lo)
        Y = lambda lvl: y0 + (lvl - datum) * E
        right = X(pts[-1].chainage_m)
        th_v = th * 0.62

        # ---- bands (rows under the datum line) ----
        lab_w = th * 17
        rows = [(f"{p.ground_label} (m)", 4.4), ("TOP OF WALL (m)", 4.4), ("BED LEVEL (m)", 4.4), ("WALL HEIGHT (m)", 3.6),
                ("CHAINAGE (m)", 3.6), ("BED GRADIENT", 1.9), ("DRAIN SECTION (m)", 1.9), ("DESIGN FLOW (l/s)", 1.9)]
        ys = [y0]
        for _, h in rows:
            ys.append(ys[-1] - h * th)
        for y in ys:
            d.line((x0 - lab_w, y), (right + th, y), layer="A-TITLE" if y in (ys[0], ys[-1]) else "S-OUTLINE")
        d.line((x0 - lab_w, ys[0]), (x0 - lab_w, ys[-1]), layer="A-TITLE")
        d.line((right + th, ys[0]), (right + th, ys[-1]), layer="A-TITLE")
        d.line((x0, ys[0]), (x0, ys[-1]), layer="S-OUTLINE")
        for (name, _), ya, yb in zip(rows, ys[:-1], ys[1:]):
            d.text(x0 - lab_w + th * 0.5, (ya + yb) / 2, name, h=th * 0.62, align="MIDDLE_LEFT")
        d.text(x0 - lab_w + th * 0.5, ys[0] + th * 0.5, f"DATUM {datum:.3f}", h=th * 0.62, align="BOTTOM_LEFT")

        # station values, rotated; skip a station whose text would overlap the last one written
        last_x = -1e9
        keep_all = {0, len(pts) - 1} | {i for i, q in enumerate(pts) if q.bed_level_ds_m is not None or q.label}
        for i, q in enumerate(pts):
            x = X(q.chainage_m)
            if i not in keep_all and x - last_x < th * 0.95:
                continue
            last_x = x
            d.line((x, ys[5]), (x, Y(q.ground_level_m)), layer="A-GRID")
            vals = [(0, [f"{q.ground_level_m:.3f}"]), (1, [f"{q.top_level_m:.3f}"]), (2, [f"{q.bed_level_m:.3f}"]),
                    (3, [f"{q.top_level_m - q.bed_level_m:.3f}"]), (4, [_ch(q.chainage_m) if q.surveyed else f"({_ch(q.chainage_m)})"])]
            if q.bed_level_ds_m is not None:
                vals[2] = (2, [f"{q.bed_level_m:.3f}", f"{q.bed_level_ds_m:.3f}"])
                vals[3] = (3, [f"{q.top_level_m - q.bed_level_m:.3f}", f"{q.top_level_m - q.bed_level_ds_m:.3f}"])
            up = -1 if p.flow == "increasing" else 1          # side of the line the water comes from
            for row, texts in vals:
                yc = (ys[row] + ys[row + 1]) / 2
                for j, t in enumerate(texts):
                    dx = -0.75 * th_v if len(texts) == 1 else (up if j == 0 else -up) * 0.75 * th_v
                    d.text(x + dx, yc, t, h=th_v, align="MIDDLE_CENTER", rot=90)

        # reach values
        for r in p.reaches:
            xa, xb = sorted((X(r.from_ch), X(r.to_ch)))
            d.line((xa, ys[5]), (xa, ys[8]), layer="S-OUTLINE")
            d.line((xb, ys[5]), (xb, ys[8]), layer="S-OUTLINE")
            xm, w = (xa + xb) / 2, xb - xa
            sec = f"{r.section.clear_width_mm / 1000:.2f} x {r.wall_height_min_mm / 1000:.2f}-{r.wall_height_max_mm / 1000:.2f}"
            for row, t in ((5, f"1 IN {r.slope_one_in:.0f}"), (6, sec), (7, f"{r.q_design_m3s * 1000:.0f}")):
                d.fit_text(xm, (ys[row] + ys[row + 1]) / 2, t, w * 0.95, (ys[row] - ys[row + 1]), h=th * 0.62)

        # ---- profile ----
        def poly(points, layer="S-OUTLINE", dashed=False):
            d.poly(points, layer=layer, closed=False, dashed=dashed)

        poly([(X(q.chainage_m), Y(q.ground_level_m)) for q in pts], layer="S-GROUND")
        poly([(X(q.chainage_m), Y(q.top_level_m)) for q in pts])
        flow_order = pts if p.flow == "increasing" else list(reversed(pts))
        bed = []
        for q in flow_order:
            bed.append((X(q.chainage_m), Y(q.bed_level_m)))
            if q.bed_level_ds_m is not None:
                bed.append((X(q.chainage_m), Y(q.bed_level_ds_m)))
        poly(bed)
        poly([(x, y - base_t * E) for x, y in bed], dashed=True)
        # walls at the ends
        for q in (pts[0], pts[-1]):
            x = X(q.chainage_m)
            b = q.bed_level_m if q.bed_level_ds_m is None else min(q.bed_level_m, q.bed_level_ds_m)
            d.line((x, Y(b) - base_t * E), (x, Y(q.top_level_m)))

        # labels on the lines, at the head end (the outfall end carries the outfall markers)
        head = pts[0] if p.flow == "increasing" else pts[-1]
        x_l = X(head.chainage_m) + (th * 0.6 if p.flow == "increasing" else -th * 0.6)
        al = "LEFT" if p.flow == "increasing" else "RIGHT"
        d.text(x_l, Y(head.ground_level_m) + th * 0.4, p.ground_label, h=th * 0.6, align=f"BOTTOM_{al}", layer="S-GROUND")
        d.text(x_l, Y(head.bed_level_m) + th * 0.4, "BED LEVEL", h=th * 0.6, align=f"BOTTOM_{al}")
        d.text(x_l, Y(head.bed_level_m) - base_t * E - th * 0.9, "BOTTOM OF BASE", h=th * 0.5, align=f"TOP_{al}")

        # reach breaks and reach titles
        top_max = max(max(q.top_level_m, q.ground_level_m) for q in pts)
        y_title = Y(top_max) + th * (7.5 if p.crossings else 4.6 if p.inflows else 2.2)
        for k, r in enumerate(p.reaches):
            xa, xb = sorted((X(r.from_ch), X(r.to_ch)))
            if k > 0:
                xbrk = X(r.from_ch)
                d.line((xbrk, Y(low)), (xbrk, y_title + th * 1.8), layer="A-LEADER")
            sec = (f"{r.section.clear_width_mm / 1000:.2f} m WIDE, WALLS {r.wall_height_min_mm / 1000:.2f}-"
                   f"{r.wall_height_max_mm / 1000:.2f} m")
            d.fit_text((xa + xb) / 2, y_title + th * 1.0, r.label.upper(), (xb - xa) * 0.95, th * 1.4, h=th * 0.8)
            d.fit_text((xa + xb) / 2, y_title, sec, (xb - xa) * 0.95, th * 1.2, h=th * 0.6)

        # crossings and inflows
        for c in p.crossings:
            q_top = _interp(pts, c.chainage_m, "top_level_m")
            xa, xb = X(c.chainage_m - c.length_m / 2), X(c.chainage_m + c.length_m / 2)
            xa, xb = max(xa, X(lo)), min(xb, right)
            d.rect(xa, Y(q_top), xb, Y(q_top) + th * 0.35)
            at_break = any(abs(r.from_ch - c.chainage_m) < 0.01 for r in p.reaches[1:])
            d.text((xa + xb) / 2 + (th * 0.5 if at_break else 0), Y(q_top) + th * 0.7, f"ROAD CROSSING {c.length_m:g} m",
                   h=th * 0.5, align="MIDDLE_LEFT", rot=90)
        for f in p.inflows:
            q_top = _interp(pts, f.chainage_m, "top_level_m")
            x = X(f.chainage_m)
            ya = Y(q_top) + th * 0.3
            d.line((x, ya + th * 3), (x, ya), layer="A-LEADER")
            d.poly([(x, ya), (x - th * 0.25, ya + th * 0.6), (x + th * 0.25, ya + th * 0.6)], layer="A-LEADER")
            d.text(x + th * 0.3, ya + th * 3, f"{f.label or 'INFLOW'} {f.area_ha:g} ha".upper(), h=th * 0.5, align="TOP_LEFT")

        # outfall
        out = pts[-1] if p.flow == "increasing" else pts[0]
        xo = X(out.chainage_m)
        side = 1 if p.flow == "increasing" else -1
        if p.outfall_bed_level_m is not None:
            yo = Y(p.outfall_bed_level_m)
            d.line((xo, yo), (xo + side * th * 3, yo), layer="S-GROUND")
            d.text(xo + side * th * 3.2, yo, f"RECEIVING DRAIN BED {p.outfall_bed_level_m:.3f}", h=th * 0.55,
                   align="MIDDLE_LEFT" if side > 0 else "MIDDLE_RIGHT", layer="S-GROUND")
        if p.outfall_hfl_m is not None:
            yh = Y(p.outfall_hfl_m)
            d.poly([(xo, yh), (xo + side * th * 3, yh)], layer="A-LEADER", closed=False, dashed=True)
            d.text(xo + side * th * 3.2, yh, f"HFL {p.outfall_hfl_m:.3f}", h=th * 0.55,
                   align="MIDDLE_LEFT" if side > 0 else "MIDDLE_RIGHT", layer="A-LEADER")
        d.text(xo, Y(max(out.top_level_m, out.ground_level_m)) + th * 0.6, "OUTFALL", h=th * 0.6, align="BOTTOM_CENTER")

        # flow arrow
        xm = X(lo) + (right - X(lo)) * 0.5
        ya = y_title + th * 3.6
        a, b = (xm - th * 3, xm + th * 3) if side > 0 else (xm + th * 3, xm - th * 3)
        d.line((a, ya), (b, ya), layer="A-LEADER")
        d.poly([(b, ya), (b - side * th * 0.8, ya + th * 0.3), (b - side * th * 0.8, ya - th * 0.3)], layer="A-LEADER")
        d.text(xm, ya + th * 0.5, "DIRECTION OF FLOW", h=th * 0.6, align="BOTTOM_CENTER")

    # ---- cross sections ----------------------------------------------------------------------------------------
    @classmethod
    def draw_sections(cls, d, p: DrainReachesParams) -> None:
        """One section per reach, in rows of up to three (two for four reaches), tops level within a row."""
        th = d.th
        n = len(p.reaches)
        per_row = 2 if n == 4 else min(3, n)
        y_row = row_bottom = 0.0
        row_start = 0
        for k, r in enumerate(p.reaches):
            s = r.section
            if k % per_row == 0:
                if k:
                    y_row = row_bottom - th * 6           # next row below the last one's labels
                row_start, x = d.count(), 0.0
            else:
                ow = s.overall_width_mm / 1000
                wmax = max([ow] + [ow + L.extra_width_m for L in s.base_layers])
                x = d.extents(row_start)[2] + th * 8 + wmax / 2 + th * 6
            RectDrain.draw(d, s, x0=x, y0=y_row)
            base = sum(L.thickness_mm for L in s.base_layers) / 1000
            y_lab = y_row + (s.top_above_gl_mm - s.wall_height_mm) / 1000 - base - th * 5.5
            d.text(x, y_lab, f"{r.label.upper()} (CH {_ch(r.from_ch)} TO {_ch(r.to_ch)})", h=th * 1.1, align="TOP_CENTER")
            d.text(x, y_lab - th * 1.6, f"{s.clear_width_mm / 1000:.2f} m CLEAR, WALL HEIGHT {r.wall_height_min_mm / 1000:.2f} "
                   f"TO {r.wall_height_max_mm / 1000:.2f} m, BED 1 IN {r.slope_one_in:.0f}", h=th * 0.8, align="TOP_CENTER")
            row_bottom = d.extents(row_start)[1]          # lowest point of this row so far


def _interp(pts: list[ProfilePoint], ch: float, attr: str) -> float:
    for a, b in zip(pts[:-1], pts[1:]):
        if min(a.chainage_m, b.chainage_m) - 1e-6 <= ch <= max(a.chainage_m, b.chainage_m) + 1e-6:
            t = 0 if b.chainage_m == a.chainage_m else (ch - a.chainage_m) / (b.chainage_m - a.chainage_m)
            return getattr(a, attr) + t * (getattr(b, attr) - getattr(a, attr))
    return getattr(pts[-1], attr)
