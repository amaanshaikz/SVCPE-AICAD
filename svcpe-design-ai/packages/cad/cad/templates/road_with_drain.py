"""Road with side drain(s): a road_section plus a rect_drain on one or both sides, drawn together."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from ..core import Check, Material, QtyRow, Template, row
from .rect_drain import DrainParams, RectDrain
from .road_section import RoadParams, RoadSection


class Kerb(BaseModel):
    name: str = "Precast CC kerb"
    width_mm: float = Field(gt=0, le=500)
    height_mm: float = Field(ge=0, le=500, description="Height of the kerb top above the road edge")
    depth_mm: float = Field(gt=0, le=1000, description="Overall depth of the kerb")
    material: Material = "concrete"


class RoadDrainParams(BaseModel):
    road: RoadParams
    drain: DrainParams
    sides: Literal["left", "right", "both"] = "both"
    gap_m: float = Field(0.0, ge=0, le=5, description="Gap between the road edge (or shoulder) and the drain's outer wall face")
    kerb: Kerb | None = None
    inlet_spacing_m: float | None = Field(None, gt=0, description="Inlets (weep openings / gullies) from the road into the drain")


class RoadWithDrain(Template):
    id = "road_with_drain"
    title = "Road with side drain"
    description = "A road cross-section with a rectangular drain on one or both sides. 'road' and 'drain' take the same fields as road_section and rect_drain."
    Params = RoadDrainParams

    @classmethod
    def checks(cls, p: RoadDrainParams) -> list[Check]:
        out = [c.model_copy(update={"param": "road." + c.param}) for c in RoadSection.checks(p.road)]
        out += [c.model_copy(update={"param": "drain." + c.param}) for c in RectDrain.checks(p.drain)]
        if p.drain.length_m > p.road.length_m + 1e-6:
            out.append(Check(level="warning", param="drain.length_m", message="Drain is longer than the road"))
        if p.kerb and p.kerb.width_mm / 1000 > p.gap_m + 1e-9:
            out.append(Check(level="warning", param="kerb.width_mm",
                             message="The kerb is wider than the gap between road and drain: it sits on the drain wall"))
        return out

    @classmethod
    def quantities(cls, p: RoadDrainParams) -> list[QtyRow]:
        n = 2 if p.sides == "both" else 1
        rows = [r.model_copy(update={"item": "Road: " + r.item}) for r in RoadSection.quantities(p.road)]
        for r in RectDrain.quantities(p.drain):
            rows.append(r.model_copy(update={"item": "Drain: " + r.item, "nos": r.nos * n, "qty": round(r.qty * n, 3),
                                             "note": (r.note + " " if r.note else "") + ("both sides" if n == 2 else f"{p.sides} side")}))
        rows += cls.edge_quantities(p, p.road.length_m)
        return rows

    @staticmethod
    def edge_quantities(p, length: float) -> list[QtyRow]:
        """Kerbs and inlets along the road edges on the drain sides."""
        n = 2 if p.sides == "both" else 1
        out = []
        if p.kerb:
            k = p.kerb
            out.append(row(k.name, "rmt", n, length, note=f"{k.width_mm:g} x {k.depth_mm:g} mm, top {k.height_mm:g} mm above road edge"))
        if p.inlet_spacing_m:
            each = int(length // p.inlet_spacing_m) + 1
            out.append(row("Inlets from road into drain", "nos", qty=each * n, note=f"at {p.inlet_spacing_m:g} m c/c"
                           + (" both sides" if n == 2 else f", {p.sides} side")))
        return out

    @classmethod
    def summary(cls, p: RoadDrainParams) -> str:
        side = "both sides" if p.sides == "both" else f"{p.sides} side"
        return f"{RoadSection.summary(p.road)} + drain on {side}: {RectDrain.summary(p.drain)}"

    @classmethod
    def heading(cls, p: RoadDrainParams) -> str:
        return RoadSection.heading(p.road).replace("TYPICAL CROSS SECTION", "TYPICAL CROSS SECTION WITH SIDE DRAIN")

    @classmethod
    def draw(cls, d, p: RoadDrainParams, x0: float = 0.0, y0: float = 0.0) -> None:
        # Drawn at true scale so the road and drain line up with each other and with ground level.
        RoadSection.draw(d, p.road, x0, y0, vy=1.0, label_side="left", ground=False)
        sh = p.road.shoulder.width_m if p.road.shoulder else 0.0
        sides_ = {"left": [-1], "right": [1], "both": [-1, 1]}[p.sides]
        if p.kerb:
            k = p.kerb
            top_edge = y0 + p.road.top_above_gl_mm / 1000 - p.road.camber_pct / 100 * p.road.width_m / 2
            for sx in sides_:
                xa = x0 + sx * (p.road.width_m / 2 + sh)
                xb = xa + sx * k.width_mm / 1000
                d.rect(min(xa, xb), top_edge + k.height_mm / 1000 - k.depth_mm / 1000, max(xa, xb), top_edge + k.height_mm / 1000,
                       k.material)
            xs = x0 + max(sides_) * (p.road.width_m / 2 + sh + k.width_mm / 2000)
            d.callout(xs, top_edge + k.height_mm / 1000, xs + max(sides_) * d.th * 6, top_edge + d.th * 8,
                      f"{k.name} {k.width_mm:g} x {k.depth_mm:g} mm", side="right" if max(sides_) > 0 else "left")
        ow = p.drain.overall_width_mm / 1000
        edge = p.road.width_m / 2 + sh
        off = edge + p.gap_m + ow / 2
        sides = {"left": [-1], "right": [1], "both": [-1, 1]}[p.sides]
        for sx in sides:
            # the right-hand drain carries labels and its main dimensions; a mirrored one is drawn plain
            RectDrain.draw(_Filter(d, labels=sx == max(sides)), p.drain, x0 + sx * off, y0)
        # one ground line: outside the drains, and in any gap between road and drain
        far = off + ow / 2
        g = max(0.6, p.road.width_m * 0.08)
        for sx in (-1, 1):
            outer = far if sx in sides else edge
            d.line((x0 + sx * outer, y0), (x0 + sx * (outer + g), y0), layer="S-GROUND")
            d.text(x0 + sx * (outer + g), y0 + d.th * 0.4, "G.L.", align="BOTTOM_RIGHT" if sx > 0 else "BOTTOM_LEFT", layer="S-GROUND")
            if sx in sides and p.gap_m > 0:
                d.line((x0 + sx * edge, y0), (x0 + sx * (edge + p.gap_m), y0), layer="S-GROUND")


class _Filter:
    """Wraps a Drafter for a drain inside the combined drawing: no ground line of its own, no small
    vertical dimensions, and (for the mirrored drain) no labels or dimensions at all."""
    def __init__(self, d, labels: bool):
        self._d, self._labels = d, labels

    def line(self, p1, p2, layer="S-OUTLINE"):
        if layer != "S-GROUND":
            self._d.line(p1, p2, layer)

    def text(self, *a, layer="A-TEXT", **kw):
        if layer != "S-GROUND":
            return self._d.text(*a, layer=layer, **kw)

    def dim_v(self, *a, **kw):
        return None

    def __getattr__(self, k):
        if not self._labels and k in ("callout", "dim_h"):
            return lambda *a, **kw: None
        return getattr(self._d, k)
