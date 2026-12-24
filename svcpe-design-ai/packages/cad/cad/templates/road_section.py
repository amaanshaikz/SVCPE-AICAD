"""Road cross-section: any stack of pavement layers, with optional cutoff walls, shoulders, widening,
and overlay on an existing road. Covers CC roads (M30 / CC 1:2:4), BT roads and paver roads."""
from __future__ import annotations

import math
from typing import Literal

from pydantic import BaseModel, Field

from ..core import Check, Layer, Material, QtyRow, Template, row


class RoadLayer(Layer):
    between_cutoffs: bool = Field(False, description="Layer sits between the cutoff walls (e.g. sand filling); width = road width - 2 x cutoff width")
    widening_only: bool = Field(False, description="Layer is laid only under the widening portion")


class Cutoff(BaseModel):
    width_mm: float = Field(225, gt=0, le=600)
    depth_mm: float = Field(200, gt=0, le=1000, description="Depth of the wall below the underside of the full-width layers")
    name: str = "CC 1:3:6 cutoff wall"
    material: Material = "lean_concrete"
    bed_mm: float = Field(0, ge=0, le=300, description="Bed under each cutoff wall, e.g. 50 mm sand")
    bed_name: str = "Sand bed under cutoff"
    bed_material: Material = "sand"


class Shoulder(BaseModel):
    width_m: float = Field(0.5, gt=0, le=3)
    thickness_mm: float = Field(112.5, gt=0, le=500, description="Average thickness")
    name: str = "Earthen shoulder"
    material: Material = "earth"


class Widening(BaseModel):
    existing_width_m: float = Field(gt=0, description="Width of the existing road that is kept")
    side: Literal["left", "right"] = "left"


class RoadParams(BaseModel):
    road_type: Literal["cc", "bt", "paver"] = "cc"
    width_m: float = Field(gt=0, le=30, description="Carriageway width (finished top surface)")
    layers: list[RoadLayer] = Field(min_length=1, description="Top to bottom")
    top_above_gl_mm: float = Field(0, ge=0, le=1500, description="Finished road level above existing ground level")
    camber_pct: float = Field(0, ge=0, le=5)
    cutoff: Cutoff | None = None
    shoulder: Shoulder | None = None
    widening: Widening | None = None
    dismantle_existing_mm: float = Field(0, ge=0, le=500, description="Existing pavement dismantled over the full width before laying (overlay)")
    existing_base_note: str | None = Field(None, description="Label for retained existing layers drawn under the new layers, e.g. 'Existing GSB & WMM retained'")
    excavation_width_m: float | None = Field(None, gt=0, description="Override; default = widest layer (or widening width)")
    excavation_depth_mm: float | None = Field(None, ge=0, description="Override; default = layer depth below GL. 0 = no excavation")
    joint_spacing_m: float | None = Field(None, gt=0, le=10, description="Transverse contraction groove spacing (CC roads)")
    longitudinal_joints: int = Field(0, ge=0, le=4)
    surface_items: list[str] = Field(default_factory=list, description="Per-sqm items over the top surface, e.g. 'Vacuum dewatering', 'Prime coat', 'Tack coat'")
    length_m: float = Field(100, gt=0, le=100000)


def _layer_span(p: RoadParams, L: RoadLayer) -> tuple[float, float]:
    """Horizontal extent (x1, x2) of a layer, centre line at x = 0."""
    W = p.width_m
    if L.widening_only and p.widening:
        ww = W - p.widening.existing_width_m
        a, b = (-W / 2, -W / 2 + ww) if p.widening.side == "left" else (W / 2 - ww, W / 2)
    elif L.between_cutoffs and p.cutoff:
        cw = p.cutoff.width_mm / 1000
        a, b = -W / 2 + cw, W / 2 - cw
    else:
        a, b = -W / 2, W / 2
    return a - L.extra_width_m / 2, b + L.extra_width_m / 2


class RoadSection(Template):
    id = "road_section"
    title = "Road cross-section"
    description = ("Any road cross-section: a stack of pavement layers (CC M30/CC 1:2:4, PCC, GSB, WMM, DBM, BC, sand, pavers) "
                   "with optional cutoff walls at the edges, shoulders, widening of an existing road, or overlay on an existing road.")
    Params = RoadParams

    @classmethod
    def checks(cls, p: RoadParams) -> list[Check]:
        out: list[Check] = []
        seen_between = False
        for i, L in enumerate(p.layers):
            if L.between_cutoffs:
                seen_between = True
                if not p.cutoff:
                    out.append(Check(level="error", param=f"layers[{i}]", message=f"'{L.name}' is marked between cutoffs but there are no cutoff walls"))
            elif seen_between and not L.widening_only:
                out.append(Check(level="error", param=f"layers[{i}]", message="Full-width layers must come above the layers between cutoff walls"))
            if L.widening_only and not p.widening:
                out.append(Check(level="error", param=f"layers[{i}]", message=f"'{L.name}' is widening-only but no widening is set"))
        if p.cutoff:
            between = sum(L.thickness_mm for L in p.layers if L.between_cutoffs)
            if between > p.cutoff.depth_mm + 1e-6:
                out.append(Check(level="error", param="cutoff.depth_mm", message=f"Layers between cutoffs ({between:g} mm) are deeper than the cutoff walls ({p.cutoff.depth_mm:g} mm)"))
            if 2 * p.cutoff.width_mm / 1000 >= p.width_m:
                out.append(Check(level="error", param="cutoff.width_mm", message="Cutoff walls are wider than the road"))
        if p.widening and p.widening.existing_width_m >= p.width_m:
            out.append(Check(level="error", param="widening.existing_width_m", message="Existing width must be less than the final width"))
        total = sum(L.thickness_mm for L in p.layers if not L.widening_only or not p.widening) + (p.cutoff.depth_mm + p.cutoff.bed_mm if p.cutoff else 0)
        if p.top_above_gl_mm > total + 1e-6 and not p.existing_base_note:
            out.append(Check(level="warning", param="top_above_gl_mm", message="Road top is higher above GL than the pavement is thick: the section will float above ground (add embankment or reduce)"))
        return out

    @classmethod
    def quantities(cls, p: RoadParams) -> list[QtyRow]:
        Lm, W = p.length_m, p.width_m
        rows: list[QtyRow] = []
        if p.dismantle_existing_mm:
            rows.append(row("Dismantling existing pavement", "cum", 1, Lm, W, p.dismantle_existing_mm / 1000))
        exc_d = p.excavation_depth_mm
        if exc_d is None:
            # layers below ground level; an overlay on an existing road needs no excavation
            stack = sum(L.thickness_mm for L in p.layers)
            exc_d = 0.0 if p.existing_base_note else max(0.0, stack - p.top_above_gl_mm)
        if exc_d > 0:
            if p.excavation_width_m:
                exc_w = p.excavation_width_m
            elif p.widening:
                exc_w = W - p.widening.existing_width_m
            else:
                exc_w = max(b - a for a, b in (_layer_span(p, L) for L in p.layers))
            rows.append(row("Excavation for roadway", "cum", 1, Lm, exc_w, exc_d / 1000))
        for L in p.layers:
            a, b = _layer_span(p, L)
            rows.append(row(L.name, "cum", 1, Lm, b - a, L.thickness_mm / 1000))
        if p.cutoff:
            c = p.cutoff
            rows.append(row(c.name, "cum", 2, Lm, c.width_mm / 1000, c.depth_mm / 1000))
            if c.bed_mm:
                rows.append(row(c.bed_name, "cum", 2, Lm, c.width_mm / 1000, c.bed_mm / 1000))
        if p.shoulder:
            s = p.shoulder
            rows.append(row(s.name, "cum", 2, Lm, s.width_m, s.thickness_mm / 1000))
        top_w = (lambda a_b: a_b[1] - a_b[0])(_layer_span(p, p.layers[0]))
        for item in p.surface_items:
            rows.append(row(item, "sqm", 1, Lm, top_w))
        if p.joint_spacing_m:
            n = math.floor(Lm / p.joint_spacing_m + 1e-9)
            rows.append(row("Groove cutting - transverse joints", "rmt", n, W, note=f"every {p.joint_spacing_m:g} m"))
        if p.longitudinal_joints:
            rows.append(row("Groove cutting - longitudinal joints", "rmt", p.longitudinal_joints, Lm))
        return rows

    @classmethod
    def summary(cls, p: RoadParams) -> str:
        kind = {"cc": "CC road", "bt": "BT road", "paver": "Paver block road"}[p.road_type]
        s = f"{kind} {p.width_m:.2f} m wide: " + " / ".join(f"{L.name} {L.thickness_mm:g}" for L in p.layers)
        if p.cutoff:
            s += f"; cutoff walls {p.cutoff.width_mm:g} x {p.cutoff.depth_mm:g}"
        if p.widening:
            s += f"; widening {p.widening.existing_width_m:.2f} -> {p.width_m:.2f} m"
        if p.dismantle_existing_mm:
            s += "; overlay on existing road"
        return s

    @classmethod
    def heading(cls, p: RoadParams) -> str:
        kind = {"cc": "C.C. ROAD", "bt": "B.T. ROAD", "paver": "PAVER BLOCK ROAD"}[p.road_type]
        if p.widening:
            return f"TYPICAL CROSS SECTION - WIDENING OF {kind} ({p.widening.existing_width_m:.2f} m TO {p.width_m:.2f} m)"
        if p.dismantle_existing_mm:
            return f"TYPICAL CROSS SECTION - {kind} {p.width_m:.2f} m WIDE ON EXISTING ROAD"
        return f"TYPICAL CROSS SECTION OF {kind} - {p.width_m:.2f} m WIDE"

    # ------------------------------------------------------------------ drawing
    @classmethod
    def vertical_scale(cls, p: RoadParams) -> float:
        W = p.width_m + (2 * p.shoulder.width_m if p.shoulder else 0)
        depth = sum(L.thickness_mm for L in p.layers) / 1000 + ((p.cutoff.depth_mm + p.cutoff.bed_mm) / 1000 if p.cutoff else 0)
        depth = max(depth, p.top_above_gl_mm / 1000, 0.1)
        return max(1.0, min(5.0, (W / 4.5) / depth))

    @classmethod
    def draw(cls, d, p: RoadParams, x0: float = 0.0, y0: float = 0.0, vy: float | None = None, label_side: str = "right", ground: bool = True) -> None:
        th = d.th
        vy = vy or cls.vertical_scale(p)
        Y = lambda mm: y0 + (mm / 1000) * vy   # mm above GL -> drawing y
        X = lambda x: x0 + x
        W = p.width_m
        sh = p.shoulder.width_m if p.shoulder else 0.0
        labels: list[tuple[float, float, str]] = []   # (px, py, text)

        top = p.top_above_gl_mm
        y = top
        full_bottom = top
        for L in p.layers:
            if L.between_cutoffs:
                continue
            if L.widening_only:
                continue
            a, b = _layer_span(p, L)
            d.rect(X(a), Y(y - L.thickness_mm), X(b), Y(y), L.material)
            wtxt = f" ({b - a:.2f} m wide)" if L.extra_width_m else ""
            labels.append((X(a + (b - a) * 0.75), Y(y - L.thickness_mm / 2), f"{L.name} - {L.thickness_mm:g} mm thk{wtxt}"))
            y -= L.thickness_mm
            full_bottom = y

        # widening-only layers under the widening portion, existing band under the rest
        if p.widening and any(L.widening_only for L in p.layers):
            yw = full_bottom
            for L in p.layers:
                if not L.widening_only:
                    continue
                a, b = _layer_span(p, L)
                d.rect(X(a), Y(yw - L.thickness_mm), X(b), Y(yw), L.material)
                labels.append((X(a + (b - a) * 0.3), Y(yw - L.thickness_mm / 2), f"{L.name} - {L.thickness_mm:g} mm thk (widening)"))
                yw -= L.thickness_mm
            ww = W - p.widening.existing_width_m
            ea, eb = (-W / 2 + ww, W / 2) if p.widening.side == "left" else (-W / 2, W / 2 - ww)
            d.rect(X(ea), Y(yw), X(eb), Y(full_bottom))
            d.fit_text(X((ea + eb) / 2), (Y(yw) + Y(full_bottom)) / 2, (p.existing_base_note or "EXISTING ROAD").upper(), eb - ea, Y(full_bottom) - Y(yw))
            bottom = yw
        elif p.existing_base_note:
            band = 150
            d.rect(X(-W / 2), Y(full_bottom - band), X(W / 2), Y(full_bottom))
            d.fit_text(X(0), (Y(full_bottom - band) + Y(full_bottom)) / 2, p.existing_base_note.upper(), W, Y(full_bottom) - Y(full_bottom - band))
            bottom = full_bottom - band
        else:
            bottom = full_bottom

        # cutoff walls and the layers between them
        if p.cutoff:
            c = p.cutoff
            cw = c.width_mm / 1000
            for sx in (-1, 1):
                a, b = (-W / 2, -W / 2 + cw) if sx < 0 else (W / 2 - cw, W / 2)
                d.rect(X(a), Y(full_bottom - c.depth_mm), X(b), Y(full_bottom), c.material)
                if c.bed_mm:
                    d.rect(X(a), Y(full_bottom - c.depth_mm - c.bed_mm), X(b), Y(full_bottom - c.depth_mm), c.bed_material)
            labels.append((X(W / 2 - cw / 2), Y(full_bottom - c.depth_mm / 2), f"{c.name} - {c.width_mm:g} x {c.depth_mm:g} mm"))
            if c.bed_mm:
                labels.append((X(W / 2 - cw / 2), Y(full_bottom - c.depth_mm - c.bed_mm / 2), f"{c.bed_name} - {c.bed_mm:g} mm"))
            yb = full_bottom
            for L in p.layers:
                if not L.between_cutoffs:
                    continue
                a, b = _layer_span(p, L)
                d.rect(X(a), Y(yb - L.thickness_mm), X(b), Y(yb), L.material)
                labels.append((X(a + (b - a) * 0.55), Y(yb - L.thickness_mm / 2), f"{L.name} - {L.thickness_mm:g} mm thk"))
                yb -= L.thickness_mm
            bottom = min(bottom, full_bottom - c.depth_mm - c.bed_mm)
            d.dim_h(X(-W / 2), X(-W / 2 + cw), Y(full_bottom - c.depth_mm - c.bed_mm), Y(bottom) - th * 1.5, f"{cw:.3f}")

        # shoulders: wedge from road edge (road-top height) down to GL at the outer edge
        if p.shoulder:
            s = p.shoulder
            hin = min(top, 2 * s.thickness_mm) if top > 0 else s.thickness_mm
            hout = max(0.0, 2 * s.thickness_mm - hin)
            for sx in (-1, 1):
                e = sx * W / 2
                o = sx * (W / 2 + s.width_m)
                d.poly([(X(e), Y(0)), (X(o), Y(0)), (X(o), Y(hout)), (X(e), Y(hin))], s.material)
            labels.append((X(W / 2 + s.width_m * 0.4), Y(hin / 2), f"{s.name} - {s.width_m:.2f} m wide, {s.thickness_mm:g} mm avg"))

        # ground line outside the road
        gx = W / 2 + sh + max(0.6, W * 0.08)
        for sx in ((-1, 1) if ground else ()):
            d.line((X(sx * (W / 2 + sh)), Y(0)), (X(sx * gx), Y(0)), layer="S-GROUND")
            d.text(X(sx * gx), Y(0) + th * 0.4, "G.L.", align="BOTTOM_RIGHT" if sx > 0 else "BOTTOM_LEFT", layer="S-GROUND")

        # dimensions under the section
        ydim = Y(bottom) - th * 4.0
        d.dim_h(X(-W / 2), X(W / 2), Y(bottom), ydim, f"{W:.3f}")
        if p.shoulder:
            for sx in (-1, 1):
                a, b = sorted((X(sx * W / 2), X(sx * (W / 2 + sh))))
                d.dim_h(a, b, Y(0), ydim, f"{sh:.3f}")
        if p.widening:
            ww = W - p.widening.existing_width_m
            wa, wb = (-W / 2, -W / 2 + ww) if p.widening.side == "left" else (W / 2 - ww, W / 2)
            ea, eb = (wb, W / 2) if p.widening.side == "left" else (-W / 2, wa)
            yd2 = ydim - th * 2.5
            d.dim_h(X(wa), X(wb), Y(bottom), yd2, f"{ww:.2f} m WIDENING")
            d.dim_h(X(ea), X(eb), Y(bottom), yd2, f"{p.widening.existing_width_m:.2f} m EXISTING")
        if top > 0 and ground:
            d.dim_v(Y(0), Y(top), X(-W / 2), X(-gx) - th * 1.5, f"{top / 1000:.3f}")
        if p.camber_pct:
            d.text(X(0), Y(top) + th * 0.9, f"CAMBER {p.camber_pct:g}%", h=th * 0.8, align="BOTTOM_CENTER")

        # callouts, stacked above the section on one side
        sx = 1 if label_side == "right" else -1
        tx = X(sx * (W / 2 + sh)) + sx * th * 3.0
        ty = Y(top) + th * 1.5 * len(labels) + th * 2.0
        for i, (px, py, s) in enumerate(sorted(labels, key=lambda t: -t[1])):
            d.callout(px, py, tx, ty - i * th * 1.5, s, side=label_side)
