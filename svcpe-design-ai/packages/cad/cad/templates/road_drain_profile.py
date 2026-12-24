"""Road with side drains designed together from one levels survey: the road's finished levels set the drain wall
tops; the drains are designed by reaches below them. Sheets: road L-section, drain L-section, typical cross
section of road and drain, drain cross sections by reach."""
from __future__ import annotations

from dataclasses import replace
from typing import Literal

from pydantic import BaseModel, Field

from .. import lsection as LS
from ..core import Check, QtyRow, Sheet, Template
from .drain_reaches import DrainReaches, DrainReachesParams
from .rect_drain import RectDrain
from .road_profile import RoadProfile, RoadProfileParams
from .road_section import RoadSection
from .road_with_drain import Kerb, RoadDrainParams, RoadWithDrain


class RoadDrainProfileParams(BaseModel):
    road: RoadProfileParams
    drain: DrainReachesParams
    sides: Literal["left", "right", "both"] = "both"
    gap_m: float = Field(0.0, ge=0, le=5)
    kerb: Kerb | None = None
    inlet_spacing_m: float | None = Field(None, gt=0)
    drain_top_above_edge_mm: float = 0.0

    def typical(self) -> RoadDrainParams:
        """The typical cross section: the road with the widest reach's drain."""
        widest = max(self.drain.reaches, key=lambda r: (r.section.clear_width_mm, r.section.wall_height_mm))
        rs = self.road.section
        edge_mm = rs.top_above_gl_mm - rs.camber_pct / 100 * rs.width_m / 2 * 1000     # road edge above ground
        top = min(1000.0, max(0.0, edge_mm + self.drain_top_above_edge_mm))
        return RoadDrainParams(road=rs.model_copy(update={"length_m": self.road.length_m}),
                               drain=widest.section.model_copy(update={"top_above_gl_mm": top}), sides=self.sides, gap_m=self.gap_m, kerb=self.kerb,
                               inlet_spacing_m=self.inlet_spacing_m)


class RoadDrainProfile(Template):
    id = "road_drain_profile"
    title = "Road with side drains from levels"
    description = "Road and side drains designed together from one levels survey, with longitudinal sections."
    Params = RoadDrainProfileParams

    @classmethod
    def checks(cls, p: RoadDrainProfileParams) -> list[Check]:
        out = [c.model_copy(update={"param": "road." + c.param}) for c in RoadProfile.checks(p.road)]
        out += [c.model_copy(update={"param": "drain." + c.param}) for c in DrainReaches.checks(p.drain)]
        t = p.typical()
        if t.kerb and t.kerb.width_mm / 1000 > t.gap_m + 1e-9:
            out.append(Check(level="warning", param="kerb.width_mm",
                             message="The kerb is wider than the gap between road and drain: it sits on the drain wall"))
        return out

    @classmethod
    def quantities(cls, p: RoadDrainProfileParams) -> list[QtyRow]:
        n = 2 if p.sides == "both" else 1
        rows = [r.model_copy(update={"item": "Road: " + r.item}) for r in RoadProfile.quantities(p.road)]
        for r in DrainReaches.quantities(p.drain):
            rows.append(r.model_copy(update={"item": "Drain: " + r.item, "nos": r.nos * n, "qty": round(r.qty * n, 3),
                                             "note": (r.note + "; " if r.note else "") + ("both sides" if n == 2 else f"{p.sides} side")}))
        return rows + RoadWithDrain.edge_quantities(p, p.road.length_m)

    @classmethod
    def summary(cls, p: RoadDrainProfileParams) -> str:
        side = "both sides" if p.sides == "both" else f"{p.sides} side"
        return f"{RoadProfile.summary(p.road)} Drains on {side}: {DrainReaches.summary(p.drain)}"

    @classmethod
    def heading(cls, p: RoadDrainProfileParams) -> str:
        return RoadProfile.heading(p.road)

    @classmethod
    def sheets(cls, p: RoadDrainProfileParams) -> list[Sheet]:
        from .. import _text_height
        road_sheets = RoadProfile.sheets(p.road)
        drain_sheets = DrainReaches.sheets(p.drain)
        t = p.typical()
        th, dec = _text_height("road_with_drain", t)
        notes = ["Drain wall tops follow the road edge levels: see the longitudinal sections."]
        if p.inlet_spacing_m:
            notes.append(f"Inlets from the road into the drain at {p.inlet_spacing_m:g} m c/c.")
        return [replace(road_sheets[0], title="ROAD LONGITUDINAL SECTION"),
                replace(drain_sheets[0], title="DRAIN LONGITUDINAL SECTION"),
                Sheet(title="TYPICAL CROSS SECTION", heading=RoadWithDrain.heading(t), text_height=th, dim_decimals=dec,
                      draw=lambda d: RoadWithDrain.draw(d, t), notes=notes),
                drain_sheets[1]]

    @classmethod
    def draw(cls, d, p: RoadDrainProfileParams, x0: float = 0.0, y0: float = 0.0) -> None:
        LS.draw(d, RoadProfile.lsection(p.road), x0, y0)


__all__ = ["RoadDrainProfile", "RoadDrainProfileParams", "RectDrain", "RoadSection"]
