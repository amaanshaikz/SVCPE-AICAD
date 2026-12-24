"""Road with drain(s) on one or both sides, on one of two bases:

- levels: one levels survey for both. The road's finished levels are designed first; the drain wall tops follow the
  road edge (finished level less the cross-fall to the edge, plus the drain top above the edge); the drains are then
  designed by reaches below them, carrying the road surface runoff and the external catchment.
- typical_section: one road section and one drain section at a uniform slope.

Kerbs and inlets: a kerb at the road edge on the drain sides, and the inlet spacing from the capacity of one inlet
against the road runoff per metre.
"""
from __future__ import annotations

import math
from typing import Any

from .. import guard
from ..calc.sheet import Step
from ..inputs import Input, prefixed
from ..templates.road_drain_profile import RoadDrainProfile
from ..templates.road_with_drain import RoadWithDrain
from . import Computed, DesignType, Infeasible, register
from . import drain as D
from . import road as R

TYPE_ID = "road_with_drain"
LEVELS = "design_basis == 'levels'"
TYPICAL = "design_basis != 'levels'"

SHARED: list[Input] = [
    Input(id="design_basis", label="Design basis", group="Basis", kind="choice", tier="required",
          choices=["levels", "typical_section"],
          help=("levels: one levels survey for road and drains (road finished levels, drain bed levels by reach, outfall "
                "check, longitudinal sections). typical_section: one road section and one drain section at a uniform slope.")),
    Input(id="length_m", label="Length (road and drains)", group="Extent", kind="number", tier="required", unit="m", min=1,
          max=50000, when=TYPICAL),
    Input(id="sides", label="Drains on", group="Extent", kind="choice", tier="required", choices=["left", "right", "both"]),
    Input(id="gap_m", label="Gap between road edge (or shoulder) and drain outer face", group="Extent", kind="number",
          tier="required", unit="m", min=0, max=5),
    Input(id="road_runoff_coefficient", label="Runoff coefficient of the road surface", group="Extent", kind="number",
          tier="suggested", min=0.05, max=1.0, suggestions={"paved road surface": 0.85},
          suggestions_source="typical value; confirm against the CPHEEO storm water manual"),
    Input(id="drain_top_above_road_edge_mm", label="Drain wall top above the road edge", group="Extent", kind="number",
          tier="required", unit="mm", min=-500, max=500, when=LEVELS,
          help="0: flush with the road edge; negative: below it (road water flows in over the wall)."),
    Input(id="kerb", label="Kerb at the road edge on the drain side", group="Edges and inlets", kind="bool", tier="optional"),
    Input(id="kerb_spec", label="Kerb (label)", group="Edges and inlets", kind="text", tier="required", when="kerb == True",
          help="e.g. 'Precast CC M25 kerb'"),
    Input(id="kerb_width_mm", label="Kerb width", group="Edges and inlets", kind="number", tier="required", unit="mm",
          min=50, max=500, when="kerb == True"),
    Input(id="kerb_height_mm", label="Kerb top above the road edge", group="Edges and inlets", kind="number",
          tier="required", unit="mm", min=0, max=500, when="kerb == True"),
    Input(id="kerb_depth_mm", label="Kerb overall depth", group="Edges and inlets", kind="number", tier="required",
          unit="mm", min=50, max=1000, when="kerb == True"),
    Input(id="inlet_capacity_lps", label="Capacity of one inlet (weep opening or gully)", group="Edges and inlets",
          kind="number", tier="optional", unit="l/s", min=0.1, max=500,
          help="With it the inlet spacing is calculated from the road runoff per metre of road."),
    Input(id="max_inlet_spacing_m", label="Widest inlet spacing allowed", group="Edges and inlets", kind="number",
          tier="default", unit="m", default=10, min=1, max=100, when="inlet_capacity_lps is not None"),
]

_KEEP = {"length_m", "design_basis"}
_road = prefixed(R.INPUTS, "road_", "Road", keep=_KEEP)
_drain = prefixed([i for i in D.INPUTS if i.id != "survey_levels"], "drain_", "Drain", keep=_KEEP)
for k, inp in enumerate(_drain):          # the drains take their levels from the road survey
    if inp.id == "drain_catchment_area_ha":
        _drain[k] = inp.model_copy(update={"label": "External catchment draining into each drain (excluding the road)",
                                           "help": "Area outside the road whose runoff reaches one drain at its downstream end."})
    if inp.id == "drain_top_above_gl_mm":
        _drain[k] = inp.model_copy(update={"when": TYPICAL})
INPUTS: list[Input] = SHARED + _road + _drain


def _part(v: dict[str, Any], prefix: str) -> dict[str, Any]:
    out = {k[len(prefix):]: x for k, x in v.items() if k.startswith(prefix)}
    out["design_basis"] = v.get("design_basis")
    if v.get("length_m") is not None:
        out["length_m"] = v["length_m"]
    return out


def _inlets(v: dict[str, Any], road_w: float, n: int, i_mm_hr: float) -> tuple[float | None, list[Step]]:
    cap = v.get("inlet_capacity_lps")
    if cap is None:
        return None, []
    c = float(v["road_runoff_coefficient"])
    q_per_m = c * i_mm_hr * (road_w / n / 10000) / 360 * 1000          # l/s per metre of road, to one drain
    s_max = float(v["max_inlet_spacing_m"])
    spacing = max(0.5, min(s_max, math.floor(float(cap) / q_per_m * 2) / 2)) if q_per_m > 0 else s_max
    step = Step(title="Inlet spacing", formula="q = C x i x (road width per drain x 1 m) / 360; spacing = inlet capacity / q",
                working=(f"q = {c:g} x {i_mm_hr:g} x ({road_w / n:g} m x 1 m = {road_w / n / 10000:.5f} ha) / 360 = "
                         f"{q_per_m:.3f} l/s per metre. Spacing = {float(cap):g} / {q_per_m:.3f} = {float(cap) / q_per_m:.1f} m, "
                         f"rounded down to 0.5 m, not more than {s_max:g} m."),
                result=f"Inlets at {spacing:g} m c/c")
    return spacing, [step]


def _kerb(v: dict[str, Any]) -> dict | None:
    if not v.get("kerb"):
        return None
    return dict(name=v["kerb_spec"], width_mm=float(v["kerb_width_mm"]), height_mm=float(v["kerb_height_mm"]),
                depth_mm=float(v["kerb_depth_mm"]))


def _finish(v, road, drain, extra_steps, spacing, n_sides, template_id=None) -> Computed:
    params = dict(road=road.params, drain=drain.params, sides=v["sides"], gap_m=float(v["gap_m"]), kerb=_kerb(v),
                  inlet_spacing_m=spacing)
    for s in road.steps:
        s.title = "Road: " + s.title
    for s in drain.steps:
        s.title = "Drain: " + s.title
    table = [("Road: " + k, x) for k, x in road.table] + [("Drain: " + k, x) for k, x in drain.table]
    if spacing:
        table.append(("Inlets", f"{spacing:g} m c/c"))
    pre, post = extra_steps
    return Computed(params=params, steps=road.steps + pre + drain.steps + post, table=table, template_id=template_id,
                    results={"road": road.results, "drain": drain.results, "inlet_spacing": spacing})


def compute(v: dict[str, Any]) -> Computed:
    return by_levels(v) if v.get("design_basis") == "levels" else typical(v)


def typical(v: dict[str, Any]) -> Computed:
    rv, dv = _part(v, "road_"), _part(v, "drain_")
    road = R.compute(rv)
    n = 2 if v["sides"] == "both" else 1
    area_ha = float(rv["width_m"]) * float(v["length_m"]) / 10000 / n
    how = (f"carriageway {float(rv['width_m']):g} m x {float(v['length_m']):g} m" + (", half to each drain" if n == 2 else ""))
    drain = D.size_drain(dv, road=(area_ha, float(v["road_runoff_coefficient"]), how))
    spacing, inlet_steps = _inlets(v, float(rv["width_m"]), n, float(dv["rainfall_intensity_mm_hr"]))
    return _finish(v, road, drain, ([], inlet_steps), spacing, n)


def by_levels(v: dict[str, Any]) -> Computed:
    rv, dv = _part(v, "road_"), _part(v, "drain_")
    road = R.by_levels(rv)
    n = 2 if v["sides"] == "both" else 1
    W = float(rv["width_m"])
    cf = float(rv["camber_pct"]) / 100
    top_off = float(v["drain_top_above_road_edge_mm"]) / 1000
    prof = road.params["profile"]
    dv["survey_levels"] = [dict(chainage_m=q["chainage_m"], ground_level_m=round(q["finished_level_m"] - cf * W / 2 + top_off, 3),
                                remark=q["label"]) for q in prof]
    dv["top_above_gl_mm"] = 0.0
    L = road.results["length_m"]
    a_road = W * L / 10000 / n
    a_ext, c_ext, c_road = float(dv["catchment_area_ha"]), float(dv["runoff_coefficient"]), float(v["road_runoff_coefficient"])
    c_eq = (c_ext * a_ext + c_road * a_road) / (a_ext + a_road)
    dv["catchment_area_ha"] = a_ext + a_road
    dv["runoff_coefficient"] = c_eq
    pre = [Step(title="Drain: catchment (road and external)", formula="C_eq = (C1 x A1 + C2 x A2) / (A1 + A2)",
                working=(f"External A1 = {a_ext:g} ha, C1 = {c_ext:g}; road A2 = {W:g} m x {L:.1f} m"
                         + (" / 2 drains" if n == 2 else "") + f" = {a_road:.4f} ha, C2 = {c_road:g}. "
                         f"C_eq = ({c_ext:g} x {a_ext:g} + {c_road:g} x {a_road:.4f}) / {a_ext + a_road:.4f}"),
                result=f"A = {a_ext + a_road:.4f} ha, C = {c_eq:.3f}"),
           Step(title="Drain: wall tops from the road levels",
                formula="Wall top = finished road level - cross-fall x half width + drain top above road edge",
                working=f"Cross-fall {cf * 100:g} % over {W / 2:g} m = {cf * W / 2:.3f} m; drain top {top_off * 1000:+g} mm",
                result="Wall tops follow the road edge along the whole length")]
    try:
        drain = D.design_by_levels(dv)
    except Infeasible as e:
        raise Infeasible(e.message, road.steps + pre + e.steps) from e
    drain.params["ground_label"] = "ROAD EDGE LEVEL"
    spacing, inlet_steps = _inlets(v, W, n, float(dv["rainfall_intensity_mm_hr"]))
    c = _finish(v, road, drain, (pre, inlet_steps), spacing, n, RoadDrainProfile.id)
    c.params["drain_top_above_edge_mm"] = top_off * 1000
    return c


def _road_p(p):
    return p.road.section if hasattr(p.road, "section") else p.road


guard.include(TYPE_ID, R.TYPE_ID, "road.", lambda c: guard.Ctx(v=_part(c.v, "road_"), r=c.r["road"], p=_road_p(c.p)))
guard.include(TYPE_ID, D.TYPE_ID, "drain.", lambda c: guard.Ctx(v=_part(c.v, "drain_"), r=c.r["drain"], p=c.p.drain))


@guard.universal(TYPE_ID, "inlet_spacing_tight", "warning",
                 "Inlets closer than 2 m apart: the inlet capacity is small for the road runoff.", "drainage basics")
def _inlets_tight(c):
    s = c.r.get("inlet_spacing")
    return s is not None and s < 2


def _parts(p):
    if hasattr(p.road, "section"):
        return [("road_section", p.road.section, "road.")] + [("rect_drain", r.section, "drain.") for r in p.drain.reaches]
    return [("road_section", p.road, "road."), ("rect_drain", p.drain, "drain.")]


def _catalogue(profiles, c):
    flags = R._catalogue(profiles, guard.Ctx(v=_part(c.v, "road_"), r=c.r["road"], p=_road_p(c.p)))
    return [f.model_copy(update={"id": f.id.replace(".catalogue", ".road.catalogue")}) for f in flags]


register(DesignType(
    id=TYPE_ID, title="Road with side drains", template=RoadWithDrain, inputs=INPUTS, compute=compute,
    description=("A road with a storm-water drain on one or both sides. From one levels survey: road finished levels, "
                 "drain wall tops at the road edge, drains by reaches with bed levels and outfall check, longitudinal "
                 "sections. Without levels: one road and one drain section. The road runoff is added to each drain; "
                 "optional kerbs and inlet spacing. Inputs as for 'road' and 'drain', prefixed road_ and drain_."),
    profile_parts=_parts, profile_check=_catalogue,
))
