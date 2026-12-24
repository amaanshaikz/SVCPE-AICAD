"""A road designed from survey levels: longitudinal section (existing and finished levels, formation, raise,
gradients) and the typical cross section. Earthwork comes from the levels, not from one typical depth."""
from __future__ import annotations

from pydantic import BaseModel, Field

from .. import lsection as LS
from ..core import Check, QtyRow, Sheet, Template, row
from .road_section import RoadParams, RoadSection


class RoadPoint(BaseModel):
    chainage_m: float
    existing_level_m: float
    finished_level_m: float
    label: str = ""
    surveyed: bool = True
    max_level_m: float | None = None


class RoadProfileParams(BaseModel):
    section: RoadParams = Field(description="Typical section; its earthwork is replaced by the levels-based earthwork")
    profile: list[RoadPoint] = Field(min_length=2, description="In chainage order")
    formation_depth_mm: float = Field(ge=0, description="Finished level down to formation (the pavement layers)")
    existing_is_road: bool = Field(False, description="The existing level is an old road surface (overlay): raise above "
                                                     "it beyond the new layers is profile correction, a shortfall is milling")
    earthwork_width_m: float = Field(gt=0)

    @property
    def length_m(self) -> float:
        return self.profile[-1].chainage_m - self.profile[0].chainage_m


def _ch(x: float) -> str:
    return f"{x:.0f}" if abs(x - round(x)) < 1e-6 else f"{x:.1f}"


class RoadProfile(Template):
    id = "road_profile"
    title = "Road with longitudinal section"
    description = "Road designed from survey levels: finished levels, formation, raise and earthwork along the length."
    Params = RoadProfileParams

    @classmethod
    def checks(cls, p: RoadProfileParams) -> list[Check]:
        return [c for c in RoadSection.checks(p.section) if c.param != "top_above_gl_mm"]

    @classmethod
    def earthwork_depths(cls, p: RoadProfileParams) -> tuple[list[float], list[float]]:
        """(cut, fill) depth at each station: existing against formation (or, for an overlay, against the new layers' underside)."""
        d = p.formation_depth_mm / 1000
        cut = [max(0.0, q.existing_level_m - (q.finished_level_m - d)) for q in p.profile]
        fill = [max(0.0, (q.finished_level_m - d) - q.existing_level_m) for q in p.profile]
        return cut, fill

    @classmethod
    def quantities(cls, p: RoadProfileParams) -> list[QtyRow]:
        sec = p.section.model_copy(update={"excavation_depth_mm": 0, "length_m": p.length_m})
        rows = RoadSection.quantities(sec)
        cut, fill = cls.earthwork_depths(p)
        pts, W = p.profile, p.earthwork_width_m

        def vol(dd):
            return sum((dd[i] + dd[i + 1]) / 2 * (pts[i + 1].chainage_m - pts[i].chainage_m) for i in range(len(pts) - 1)) * W
        note = f"from levels at {len(pts)} stations, width {W:.2f} m"
        if p.existing_is_road:
            extra = [row("Milling / dismantling existing surface to suit levels", "cum", qty=vol(cut), L=p.length_m, B=W, note=note),
                     row("Profile correction course", "cum", qty=vol(fill), L=p.length_m, B=W, note=note)]
        else:
            extra = [row("Earthwork excavation for roadway (box cutting)", "cum", qty=vol(cut), L=p.length_m, B=W, note=note),
                     row("Earthwork filling in embankment below formation", "cum", qty=vol(fill), L=p.length_m, B=W, note=note)]
        return [r for r in extra if r.qty > 0] + rows

    @classmethod
    def summary(cls, p: RoadProfileParams) -> str:
        raise_ = [q.finished_level_m - q.existing_level_m for q in p.profile]
        return (RoadSection.summary(p.section.model_copy(update={"length_m": p.length_m}))
                + f" Finished level {min(raise_):.3f} to {max(raise_):.3f} m above existing along Ch "
                  f"{_ch(p.profile[0].chainage_m)}-{_ch(p.profile[-1].chainage_m)}.")

    @classmethod
    def heading(cls, p: RoadProfileParams) -> str:
        return f"LONGITUDINAL SECTION OF ROAD - CH {_ch(p.profile[0].chainage_m)} TO {_ch(p.profile[-1].chainage_m)}"

    @classmethod
    def lsection(cls, p: RoadProfileParams) -> LS.LSection:
        pts = p.profile
        d = p.formation_depth_mm / 1000
        chs = [q.chainage_m for q in pts]
        g = [(b.finished_level_m - a.finished_level_m) / (b.chainage_m - a.chainage_m) for a, b in zip(pts, pts[1:])]
        spans, start = [], 0
        for i in range(1, len(g) + 1):               # join segments of the same grade (to 1 in 10000)
            if i == len(g) or abs(g[i] - g[start]) > 1e-4:
                gg = g[start]
                txt = "LEVEL" if abs(gg) < 1e-5 else f"{'+' if gg > 0 else '-'}1 IN {1 / abs(gg):.0f}"
                spans.append((chs[start], chs[i], txt))
                start = i
        cut, fill = cls.earthwork_depths(p)
        lines = [LS.Line("FINISHED ROAD LEVEL", [q.finished_level_m for q in pts]),
                 LS.Line("EXISTING LEVEL", [q.existing_level_m for q in pts], layer="S-GROUND"),
                 LS.Line("FORMATION", [q.finished_level_m - d for q in pts], dashed=True)]
        rows = [LS.Row("EXISTING LEVEL (m)", [f"{q.existing_level_m:.3f}" for q in pts]),
                LS.Row("FINISHED LEVEL (m)", [f"{q.finished_level_m:.3f}" for q in pts]),
                LS.Row("FORMATION LEVEL (m)", [f"{q.finished_level_m - d:.3f}" for q in pts]),
                LS.Row("RAISE ABOVE EXISTING (m)", [f"{q.finished_level_m - q.existing_level_m:.3f}" for q in pts], 3.6),
                LS.Row("CUT / FILL AT FORMATION (m)", [f"C {c:.2f}" if c > 0.0005 else f"F {f:.2f}" if f > 0.0005 else "0"
                                                        for c, f in zip(cut, fill)], 3.6)]
        markers = []
        for q in pts:          # a maximum level is marked at its own level, with what it is
            if q.max_level_m is not None:
                markers.append(LS.Marker(q.chainage_m, (q.label + ": " if q.label else "") + f"MAX {q.max_level_m:.3f}", q.max_level_m))
            elif q.label:
                markers.append(LS.Marker(q.chainage_m, q.label))
        return LS.LSection(chainages=chs, lines=lines, rows=rows, span_rows=[LS.SpanRow("GRADIENT", spans)],
                           markers=markers, surveyed=[q.surveyed for q in pts])

    @classmethod
    def sheets(cls, p: RoadProfileParams) -> list[Sheet]:
        from .. import _text_height
        sec = cls.lsection(p)
        th_x, dec = _text_height("road_section", p.section)
        notes = ["Levels in metres.", f"Vertical scale exaggerated {LS.exaggeration(sec):g} times.",
                 "Finished level is the top of the pavement at the centre line; formation is the underside of the pavement layers."]
        x_notes = (["Layer thicknesses are exaggerated for clarity (NOT TO SCALE). Dimensions govern."]
                   if RoadSection.vertical_scale(p.section) > 1.01 else [])
        return [Sheet(title="LONGITUDINAL SECTION", heading=cls.heading(p), text_height=LS.text_height(sec), dim_decimals=3,
                      draw=lambda d: LS.draw(d, sec), notes=notes),
                Sheet(title="TYPICAL CROSS SECTION", heading=RoadSection.heading(p.section), text_height=th_x, dim_decimals=dec,
                      draw=lambda d: RoadSection.draw(d, p.section), notes=x_notes)]

    @classmethod
    def draw(cls, d, p: RoadProfileParams, x0: float = 0.0, y0: float = 0.0) -> None:
        LS.draw(d, cls.lsection(p), x0, y0)
