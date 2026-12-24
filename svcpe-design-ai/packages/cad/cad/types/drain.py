"""Storm-water drain (rectangular), on one of two bases:

- levels: designed along its length from survey levels: flow building up from the head, reaches with their own
  sections and bed gradients, bed levels (least excavation), outfall check, longitudinal section.
- uniform_slope: one section for the whole length at a given bed slope (when there is no levels survey).

Calculated: design flow (rational method), section size (Manning, smallest section with the freeboard), velocity,
capacity, and with levels the reaches, bed levels and outfall. Engineer inputs: catchment, runoff, rainfall,
levels or slope, space, wall system and member sizes (structural design of members is flagged as a note).
"""
from __future__ import annotations

from typing import Any

from .. import guard
from ..calc import hydraulics as hy
from ..calc import profile as P
from ..calc.sheet import Step
from ..inputs import Column, Input
from ..templates.drain_reaches import DrainReaches, DrainReachesParams
from ..templates.rect_drain import RectDrain
from . import Computed, DesignType, Infeasible, register

TYPE_ID = "drain"
WALL = {   # wall system -> hatch material
    "rcc": "concrete",
    "pcc": "lean_concrete",
    "brick_masonry": "masonry",
    "stone_masonry": "masonry",
}
LEVELS = "design_basis == 'levels'"
UNIFORM = "design_basis != 'levels'"
MANNING = "V = (1/n) x R^(2/3) x S^(1/2), Q = V x A, R = A / P; rectangular A = b x y, P = b + 2y"
RATIONAL_REF = "Rational method; CPHEEO Manual on Storm Water Drainage Systems"

INPUTS: list[Input] = [
    Input(id="design_basis", label="Design basis", group="Basis", kind="choice", tier="required",
          choices=["levels", "uniform_slope"],
          help=("levels: from survey levels along the drain (L-section, sections by reach, bed levels, outfall check). "
                "uniform_slope: one section for the whole length at a given bed slope, when there is no levels survey.")),
    Input(id="length_m", label="Drain length", group="Extent", kind="number", tier="required", unit="m", min=1, max=20000,
          when=UNIFORM),

    Input(id="survey_levels", label="Ground levels along the drain line", group="Survey and outfall", kind="table",
          tier="required", when=LEVELS, min_rows=2,
          columns=[Column(id="chainage_m", label="Chainage", kind="chainage", unit="m", min=-100000, max=100000),
                   Column(id="ground_level_m", label="Ground level", unit="m", min=-500, max=9000),
                   Column(id="remark", label="Remark", kind="text", required=False)],
          help="From the levels survey along the drain line (road edge), e.g. every 10 to 30 m. Paste from a spreadsheet or import the survey file."),
    Input(id="flow_direction", label="Water flows towards", group="Survey and outfall", kind="choice", tier="required",
          choices=["increasing_chainage", "decreasing_chainage"], when=LEVELS,
          help="The outfall is at the downstream end."),
    Input(id="min_bed_slope_one_in", label="Flattest bed gradient allowed (1 in N)", group="Survey and outfall",
          kind="number", tier="required", unit="1 in N", min=10, max=10000, when=LEVELS,
          help="Where the ground is flatter or rises, the bed is laid at this gradient and the drain gets deeper; where the ground falls faster, the bed follows it."),
    Input(id="outfall_bed_level_m", label="Bed level of the receiving drain or nallah at the outfall", group="Survey and outfall",
          kind="number", tier="optional", unit="m", min=-500, max=9000, when=LEVELS,
          help="To check that the drain discharges by gravity."),
    Input(id="outfall_hfl_m", label="High flood level in the receiving drain", group="Survey and outfall", kind="number",
          tier="optional", unit="m", min=-500, max=9000, when=LEVELS),
    Input(id="reach_breaks_m", label="Chainages where the section changes (leave empty for the app to choose)",
          group="Survey and outfall", kind="numbers", tier="optional", unit="m", min=-100000, max=100000, when=LEVELS),
    Input(id="min_reach_length_m", label="Shortest reach (the width changes no more often than this)", group="Survey and outfall",
          kind="number", tier="default", unit="m", default=100, min=5, max=2000, when=LEVELS,
          help="Lower it for long drains where the flow grows quickly."),
    Input(id="min_wall_height_mm", label="Shallowest wall allowed", group="Survey and outfall", kind="number",
          tier="default", unit="mm", default=300, min=100, max=3000, when=LEVELS,
          help="At the head the flow is small; walls are not made shallower than this (cleaning, house connections)."),

    Input(id="catchment_area_ha", label="Catchment area draining to the outfall end", group="Hydrology", kind="number",
          tier="required", unit="ha", min=0.001, max=5000, help="All the area whose runoff reaches the drain, at its downstream end."),
    Input(id="catchment_spread", label="How the catchment enters the drain", group="Hydrology", kind="choice",
          tier="required", choices=["along_length", "at_head"], when=LEVELS,
          help="along_length: evenly along the drain (street frontage). at_head: all at the upstream end. Point inflows (side drains) are given separately and are part of the total area."),
    Input(id="point_inflows", label="Point inflows (side drains or culverts joining)", group="Hydrology", kind="table",
          tier="optional", when=LEVELS,
          columns=[Column(id="chainage_m", label="Chainage", kind="chainage", unit="m", min=-100000, max=100000),
                   Column(id="area_ha", label="Area draining in", unit="ha", min=0.0001, max=5000),
                   Column(id="label", label="Name", kind="text", required=False)]),
    Input(id="runoff_coefficient", label="Runoff coefficient C", group="Hydrology", kind="number", tier="suggested",
          min=0.05, max=1.0, help="Weighted for the catchment's surfaces.",
          suggestions={"roofs and paved areas": 0.85, "dense commercial": 0.8, "dense residential": 0.65,
                       "medium-density residential": 0.5, "low-density / open plots": 0.35, "parks and unpaved": 0.2},
          suggestions_source="typical values; confirm against the CPHEEO storm water manual"),
    Input(id="rainfall_intensity_mm_hr", label="Design rainfall intensity", group="Hydrology", kind="number",
          tier="required", unit="mm/hr", min=5, max=500,
          help="For the design return period and the time of concentration, from the local IDF curve."),
    Input(id="return_period_yr", label="Design return period", group="Hydrology", kind="integer", tier="optional",
          unit="years", min=1, max=100, help="Recorded on the calculation sheet."),

    Input(id="slope_one_in", label="Bed slope (1 in N)", group="Hydraulics", kind="number", tier="required",
          unit="1 in N", min=10, max=10000, when=UNIFORM, help="From the levels along the drain."),
    Input(id="manning_n", label="Manning's roughness n", group="Hydraulics", kind="number", tier="suggested",
          min=0.009, max=0.05,
          suggestions={"concrete, float finish": 0.015, "concrete, unfinished formwork": 0.017,
                       "brick masonry, cement plastered": 0.015, "stone masonry": 0.025},
          suggestions_source="Chow, Open-Channel Hydraulics (typical values)"),
    Input(id="freeboard_mm", label="Freeboard above design flow", group="Hydraulics", kind="number", tier="suggested",
          unit="mm", min=0, max=1000, suggestions={"SVCPE Bodhan drain": 150}, suggestions_source="SVCPE golden set"),
    Input(id="min_velocity_m_s", label="Minimum velocity at design flow (self-cleansing)", group="Hydraulics",
          kind="number", tier="default", unit="m/s", default=0.6, min=0.1, max=3,
          help="Below this, silt settles. Confirm against the CPHEEO manual."),
    Input(id="max_velocity_m_s", label="Maximum velocity at design flow", group="Hydraulics", kind="number",
          tier="default", unit="m/s", default=3.0, min=0.5, max=10, help="Above this, the lining erodes."),

    Input(id="available_width_m", label="Space available for the drain (outside face to outside face)",
          group="Space", kind="number", tier="required", unit="m", min=0.2, max=20),
    Input(id="max_depth_mm", label="Maximum wall height", group="Space", kind="number", tier="optional",
          unit="mm", min=100, max=5000,
          help="Limit from utilities, rock, water table or the outfall level; with levels, anywhere along the drain."),
    Input(id="top_above_gl_mm", label="Wall top above ground level", group="Space", kind="number",
          tier="suggested", unit="mm", min=0, max=1000, suggestions={"flush with ground": 0},
          suggestions_source="common practice"),
    Input(id="min_clear_width_mm", label="Narrowest clear width allowed", group="Space", kind="number",
          tier="default", unit="mm", default=300, min=150, max=3000, help="So the drain can be cleaned."),
    Input(id="size_step_mm", label="Size rounding step", group="Space", kind="number", tier="default",
          unit="mm", default=50, min=10, max=200),
    Input(id="fixed_clear_width_mm", label="Fixed clear width (check a chosen width instead of sizing)",
          group="Space", kind="number", tier="optional", unit="mm", min=150, max=5000),
    Input(id="fixed_wall_height_mm", label="Fixed wall height", group="Space", kind="number",
          tier="optional", unit="mm", min=150, max=5000, when=f"fixed_clear_width_mm is not None and {UNIFORM}"),

    Input(id="wall_system", label="Wall system", group="Structure", kind="choice", tier="required",
          choices=["rcc", "pcc", "brick_masonry", "stone_masonry"]),
    Input(id="wall_spec", label="Wall material and grade", group="Structure", kind="text", tier="required",
          help="As it should read on the drawing, e.g. 'RCC M25', 'PCC M15', 'Brick masonry in CM 1:6'."),
    Input(id="wall_thickness_mm", label="Wall thickness", group="Structure", kind="number", tier="required",
          unit="mm", min=50, max=1000),
    Input(id="base_layers", label="Base layers, top to bottom (base slab, PCC, bedding)", group="Structure",
          kind="layers", tier="required"),
    Input(id="rebar_bar", label="Wall reinforcement bar", group="Structure", kind="text", tier="required",
          when="wall_system == 'rcc'", help="e.g. Y10"),
    Input(id="rebar_spacing_mm", label="Bar spacing", group="Structure", kind="number", tier="required", unit="mm",
          min=75, max=450, when="wall_system == 'rcc'"),
    Input(id="rebar_cover_mm", label="Clear cover to bars", group="Structure", kind="number", tier="required",
          unit="mm", min=20, max=75, when="wall_system == 'rcc'"),

    Input(id="cover", label="Cover slabs", group="Cover slab", kind="choice", tier="required",
          choices=["none", "crossings", "full"], help="None (open drain), at road crossings only, or the full length."),
    Input(id="crossings", label="Number of road crossings", group="Cover slab", kind="integer", tier="required",
          min=1, max=500, when=f"cover == 'crossings' and {UNIFORM}"),
    Input(id="crossing_chainages_m", label="Chainages of the road crossings", group="Cover slab", kind="numbers",
          tier="required", unit="m", min=-100000, max=100000, when=f"cover == 'crossings' and {LEVELS}"),
    Input(id="crossing_length_m", label="Covered length per crossing", group="Cover slab", kind="number",
          tier="required", unit="m", min=0.5, max=60, when="cover == 'crossings'"),
    Input(id="cover_load", label="Load on the cover", group="Cover slab", kind="choice", tier="required",
          choices=["pedestrian", "vehicular"], when="cover in ('crossings', 'full')"),
    Input(id="cover_slab_spec", label="Cover slab material and grade", group="Cover slab", kind="text",
          tier="required", when="cover in ('crossings', 'full')", help="e.g. 'RCC M30'"),
    Input(id="cover_slab_thickness_mm", label="Cover slab thickness", group="Cover slab", kind="number",
          tier="required", unit="mm", min=50, max=500, when="cover in ('crossings', 'full')"),
    Input(id="cover_slab_steel_kg_cum", label="Cover slab steel", group="Cover slab", kind="number", tier="required",
          unit="kg/cum", min=0, max=250, when="cover in ('crossings', 'full')", help="0 for an unreinforced slab."),

    Input(id="plaster", label="Plaster on wall faces", group="Finishes", kind="choice", tier="optional",
          choices=["inner", "both"]),
    Input(id="coping_mm", label="Coping thickness", group="Finishes", kind="number", tier="optional", unit="mm",
          min=25, max=300),
    Input(id="bed_coat_mm", label="Wearing coat on the bed", group="Finishes", kind="number", tier="optional",
          unit="mm", min=20, max=200),
    Input(id="benching_mm", label="V-benching (average thickness)", group="Finishes", kind="number", tier="optional",
          unit="mm", min=10, max=200),
]
LEVELS_ONLY = {i.id for i in INPUTS if i.when and LEVELS in i.when} | {"design_basis"}


def compute(v: dict[str, Any]) -> Computed:
    return design_by_levels(v) if v.get("design_basis") == "levels" else size_drain(v)


# ---- uniform slope: one section --------------------------------------------------------------------------------

def size_drain(v: dict[str, Any], road: tuple[float, float, str] | None = None) -> Computed:
    """Size and describe one drain at a uniform slope. `road`: (road area per drain in ha, its runoff coefficient, wording)."""
    L = float(v["length_m"])
    C, i, A = float(v["runoff_coefficient"]), float(v["rainfall_intensity_mm_hr"]), float(v["catchment_area_ha"])
    n, N = float(v["manning_n"]), float(v["slope_one_in"])
    S = 1.0 / N
    fb = float(v["freeboard_mm"]) / 1000
    t = float(v["wall_thickness_mm"]) / 1000
    step = float(v["size_step_mm"]) / 1000
    steps: list[Step] = []

    rp = f" ({v['return_period_yr']}-year return period)" if v.get("return_period_yr") else ""
    if road:
        ar, cr, how = road
        q = (C * A + cr * ar) * i / 360.0
        steps.append(Step(title="Design flow (rational method, composite catchment)",
                          formula="Q = (C1 x A1 + C2 x A2) x i / 360   [Q m3/s, i mm/hr, A ha]",
                          working=(f"External catchment: C1 = {C:g}, A1 = {A:g} ha. Road surface: C2 = {cr:g}, A2 = {ar:.4f} ha "
                                   f"({how}). i = {i:g} mm/hr{rp}.\nQ = ({C:g} x {A:g} + {cr:g} x {ar:.4f}) x {i:g} / 360"),
                          result=f"Q = {q:.4f} m3/s ({q * 1000:.1f} l/s)", ref=RATIONAL_REF))
    else:
        q = hy.rational_q(C, i, A)
        steps.append(Step(title="Design flow (rational method)", formula="Q = C x i x A / 360   [Q m3/s, i mm/hr, A ha]",
                          working=f"C = {C:g}, i = {i:g} mm/hr{rp}, A = {A:g} ha\nQ = {C:g} x {i:g} x {A:g} / 360",
                          result=f"Q = {q:.4f} m3/s ({q * 1000:.1f} l/s)", ref=RATIONAL_REF))
    steps.append(Step(title="Bed slope and roughness", working=f"S = 1 / {N:g} = {S:.6f}; Manning's n = {n:g}",
                      result=f"S = {S:.6f}, n = {n:g}"))

    b_max = float(v["available_width_m"]) - 2 * t
    b_min = float(v["min_clear_width_mm"]) / 1000
    h_max = float(v["max_depth_mm"]) / 1000 if v.get("max_depth_mm") else None
    if v.get("fixed_clear_width_mm"):
        b = float(v["fixed_clear_width_mm"]) / 1000
        H = float(v["fixed_wall_height_mm"]) / 1000 if v.get("fixed_wall_height_mm") else None
        r = hy.check_rect(q, b, S, n, fb, H, step)
        steps.append(Step(title="Check of the engineer's chosen section", formula=MANNING,
                          working=(f"Clear width b = {b:.3f} m (engineer). Normal depth for Q: y = {r.y_n:.3f} m. "
                                   + (f"Wall height H = {r.wall_h:.3f} m (engineer)." if H else
                                      f"Wall height H = y + freeboard = {r.y_n:.3f} + {fb:.3f}, rounded up to {step * 1000:g} mm.")),
                          result=f"b = {b:.3f} m, y = {r.y_n:.3f} m, H = {r.wall_h:.3f} m"))
    else:
        _space_ok(v, b_min, b_max, t, steps)
        r = hy.size_rect(q, S, n, fb, b_min, b_max, h_max, step)
        if r is None:
            raise Infeasible(f"No rectangular section between {b_min:.2f} m and {b_max:.2f} m clear width"
                             + (f" and within {h_max:.2f} m wall height" if h_max else "")
                             + f" carries {q * 1000:.1f} l/s at a slope of 1 in {N:g}. Widen the space, allow more depth, "
                             "steepen the slope or split the flow.", steps)
        steps.append(Step(title="Section sizing (Manning)", formula=MANNING,
                          working=(f"Clear width tried from {b_min:.2f} m to {b_max:.2f} m (space {float(v['available_width_m']):.2f} m "
                                   f"less 2 walls of {t * 1000:g} mm) in {step * 1000:g} mm steps"
                                   + (f", wall height up to {h_max:.2f} m" if h_max else "")
                                   + f". For each width: normal depth y for Q, then H = y + freeboard ({fb * 1000:g} mm) rounded up. "
                                   f"Chosen: the smallest b x H ({r.candidates} widths tried)."),
                          result=f"b = {r.b:.3f} m, y = {r.y_n:.3f} m, H = {r.wall_h:.3f} m"))
    steps.append(Step(title="Velocity at design flow", formula="V = Q / (b x y)",
                      working=f"V = {q:.4f} / ({r.b:.3f} x {r.y_n:.3f})", result=f"V = {r.v:.2f} m/s",
                      ref=f"Limits {float(v['min_velocity_m_s']):g} to {float(v['max_velocity_m_s']):g} m/s (inputs)"))
    steps.append(Step(title="Capacity check", formula="Q_cap at depth H - freeboard",
                      working=f"Depth {r.wall_h - fb:.3f} m: Q_cap = {r.q_cap:.4f} m3/s against Q = {q:.4f} m3/s",
                      result=("OK" if r.q_cap >= q * (1 - 1e-6) else "NOT ENOUGH") + f" ({r.q_cap / q * 100:.0f}% of design flow)"))
    overall = r.b + 2 * t
    steps.append(Step(title="Overall width", formula="b + 2 x wall thickness",
                      working=f"{r.b:.3f} + 2 x {t:.3f} = {overall:.3f} m; space available {float(v['available_width_m']):.3f} m",
                      result=f"{overall:.3f} m"))

    params = drain_params(v, r.b, r.wall_h, L)
    reach = dict(label="", q_design=q, clear_width_m=r.b, flow_depth_m=r.y_n, wall_height_m=r.wall_h,
                 wall_height_max_m=r.wall_h, ch_hmax=None, velocity=r.v, capacity=r.q_cap, overall_width_m=overall,
                 slope_one_in=N)
    results = dict(mode="uniform_slope", q_design=q, clear_width_m=r.b, flow_depth_m=r.y_n, wall_height_m=r.wall_h,
                   velocity=r.v, capacity=r.q_cap, overall_width_m=overall, available_width_m=float(v["available_width_m"]),
                   max_depth_m=h_max, fixed=bool(v.get("fixed_clear_width_mm")), reaches=[reach])
    table = [("Design flow", f"{q:.4f} m3/s ({q * 1000:.1f} l/s)"), ("Clear width", f"{r.b:.3f} m"),
             ("Flow depth at design flow", f"{r.y_n:.3f} m"), ("Wall height (incl. freeboard)", f"{r.wall_h:.3f} m"),
             ("Velocity at design flow", f"{r.v:.2f} m/s"), ("Capacity", f"{r.q_cap:.4f} m3/s"),
             ("Overall width", f"{overall:.3f} m")]
    return Computed(params=params, steps=steps, results=results, table=table)


def _space_ok(v: dict[str, Any], b_min: float, b_max: float, t: float, steps: list[Step]) -> None:
    if b_max < b_min:
        raise Infeasible(f"The space ({float(v['available_width_m']):.2f} m) less two walls ({t * 1000:g} mm each) leaves "
                         f"{max(b_max, 0):.2f} m, under the narrowest clear width allowed ({b_min:.2f} m).", steps)


def drain_params(v: dict[str, Any], b: float, H: float, L: float, n_crossings: int | None = None,
                 height_label: str | None = None, name: str | None = None) -> dict:
    """Section parameters. n_crossings: crossings on this stretch (levels mode); None reads the count input."""
    p: dict[str, Any] = dict(
        clear_width_mm=round(b * 1000), wall_height_mm=round(H * 1000), wall_thickness_mm=float(v["wall_thickness_mm"]),
        wall_name=f"{v['wall_spec']} side walls", wall_material=WALL[v["wall_system"]], base_layers=v["base_layers"],
        top_above_gl_mm=float(v["top_above_gl_mm"]), freeboard_mm=float(v["freeboard_mm"]), length_m=round(L, 3),
        nominal_name=name or f"{b:.2f} x {H:.2f} m drain", wall_height_label=height_label,
    )
    if v["wall_system"] == "rcc":
        p["rebar"] = dict(bar=v["rebar_bar"], spacing_mm=float(v["rebar_spacing_mm"]), cover_mm=float(v["rebar_cover_mm"]))
    if v["cover"] == "full" or (v["cover"] == "crossings" and (n_crossings is None or n_crossings > 0)):
        n = 0 if v["cover"] == "full" else (int(v["crossings"]) if n_crossings is None else n_crossings)
        covered = L if v["cover"] == "full" else min(L, n * float(v["crossing_length_m"]))
        p["cover_slab"] = dict(name=f"{v['cover_slab_spec']} cover slab", thickness_mm=float(v["cover_slab_thickness_mm"]),
                               covered_length_m=round(covered, 3), crossings=n,
                               steel_kg_per_cum=float(v["cover_slab_steel_kg_cum"]))
    if v.get("plaster"):
        p["plaster"] = dict(faces=v["plaster"])
    if v.get("coping_mm"):
        p["coping"] = dict(thickness_mm=float(v["coping_mm"]))
    if v.get("bed_coat_mm"):
        p["bed_coat"] = dict(thickness_mm=float(v["bed_coat_mm"]))
    if v.get("benching_mm"):
        p["benching_mm"] = float(v["benching_mm"])
    return p


# ---- levels: designed along the length -------------------------------------------------------------------------

def _f(x: float) -> str:
    return f"{x:.0f}" if abs(x - round(x)) < 1e-6 else f"{x:.1f}"


def design_by_levels(v: dict[str, Any]) -> Computed:
    C, i, A = float(v["runoff_coefficient"]), float(v["rainfall_intensity_mm_hr"]), float(v["catchment_area_ha"])
    n = float(v["manning_n"])
    fb = float(v["freeboard_mm"]) / 1000
    t = float(v["wall_thickness_mm"]) / 1000
    step = float(v["size_step_mm"]) / 1000
    top_gl = float(v["top_above_gl_mm"]) / 1000
    s_min = 1.0 / float(v["min_bed_slope_one_in"])
    min_len = float(v["min_reach_length_m"])
    inc = v["flow_direction"] == "increasing_chainage"
    steps: list[Step] = []

    levels = [(float(r["chainage_m"]), float(r["ground_level_m"]), r.get("remark") or "") for r in v["survey_levels"]]
    chs = sorted(c for c, _, _ in levels)
    lo, hi = chs[0], chs[-1]
    L = hi - lo
    if L <= 0:
        raise Infeasible("The survey levels must cover a length along the drain (at least two different chainages).", steps)
    head_ch, out_ch = (lo, hi) if inc else (hi, lo)
    x_of = lambda ch: P.x_of(ch, lo, hi, inc)

    inflows = [(float(r["chainage_m"]), float(r["area_ha"]), r.get("label") or "") for r in (v.get("point_inflows") or [])]
    crossings = [float(c) for c in (v.get("crossing_chainages_m") or [])] if v["cover"] == "crossings" else []
    breaks = [float(b) for b in (v.get("reach_breaks_m") or [])]
    if v["cover"] == "crossings" and not crossings:
        raise Infeasible("Give the chainage of each road crossing (crossing_chainages_m).", steps)
    for ch, a, name in inflows:
        if not lo - 1e-6 <= ch <= hi + 1e-6:
            raise Infeasible(f"Point inflow at Ch {_f(ch)} is outside the survey (Ch {_f(lo)} to {_f(hi)}).", steps)
        if x_of(ch) >= L - 1e-6:
            raise Infeasible(f"Point inflow at Ch {_f(ch)} is at the outfall end, so it does not pass through this drain: "
                             "leave it out of the inflows and the catchment.", steps)
    if sum(a for _, a, _ in inflows) > A + 1e-9:
        raise Infeasible(f"The point inflows add up to {sum(a for _, a, _ in inflows):g} ha, more than the total catchment "
                         f"({A:g} ha). The total must include them.", steps)
    for b in breaks:
        if not lo + 1e-6 < b < hi - 1e-6:
            raise Infeasible(f"Section change at Ch {_f(b)} must be inside the drain (Ch {_f(lo)} to {_f(hi)}).", steps)
    extra = ([(ch, f"inflow {a:g} ha" + (f" ({nm})" if nm else "")) for ch, a, nm in inflows]
             + [(ch, "road crossing") for ch in crossings] + [(b, "section change") for b in breaks])
    try:
        st = P.build_stations(levels, inc, top_gl, extra)
    except P.ProfileError as e:
        raise Infeasible(f"Survey: {e}.", steps) from e

    gl_head, gl_out = st[0].gl, st[-1].gl
    fall = gl_head - gl_out
    rp = f" ({v['return_period_yr']}-year return period)" if v.get("return_period_yr") else ""
    surveyed = [s for s in st if s.surveyed]
    sgaps = [(b.x - a.x, a, b) for a, b in zip(surveyed[:-1], surveyed[1:])]
    gap, ga, gb = max(sgaps, key=lambda g: g[0])
    steps.append(Step(
        title="Survey and direction of flow",
        working=(f"{len(levels)} surveyed ground levels from Ch {_f(lo)} to Ch {_f(hi)}; water flows towards Ch {_f(out_ch)} "
                 f"(the outfall). Ground at the head {gl_head:.3f} m, at the outfall {gl_out:.3f} m: "
                 + (f"falls {fall:.3f} m (1 in {L / fall:.0f} overall)." if fall > 1e-6 else f"rises {-fall:.3f} m towards the outfall.")
                 + f" Wall top = ground + {top_gl * 1000:g} mm."
                 + (f" Points added (levels interpolated): {len(st) - len(levels)}." if len(st) > len(levels) else "")),
        result=f"Length {L:.1f} m"))

    flow = P.Flow(c=C, i=i, total_ha=A, spread=v["catchment_spread"], inflows=[(x_of(ch), a) for ch, a, _ in inflows], length=L)
    a_pts = sum(a for _, a, _ in inflows)
    spread_txt = ("evenly along the length" if v["catchment_spread"] == "along_length" else "at the head (upstream end)")
    q_out = flow.q_before(L)
    steps.append(Step(
        title="Design flow along the drain (rational method)",
        formula="Q(x) = C x i x A(x) / 360   [Q m3/s, i mm/hr, A ha]; A(x) = area whose runoff has entered above point x",
        working=(f"C = {C:g}, i = {i:g} mm/hr{rp}. Total catchment {A:g} ha: {A - a_pts:g} ha enters {spread_txt}"
                 + ("; point inflows: " + "; ".join(f"{a:g} ha at Ch {_f(ch)}" + (f" ({nm})" if nm else "") for ch, a, nm in inflows)
                    if inflows else "")
                 + ". Each reach carries the flow at its lower end."),
        result=f"Q at the outfall = {q_out:.4f} m3/s ({q_out * 1000:.1f} l/s)", ref=RATIONAL_REF))

    b_min = float(v["min_clear_width_mm"]) / 1000
    b_max = float(v["available_width_m"]) - 2 * t
    h_max = float(v["max_depth_mm"]) / 1000 if v.get("max_depth_mm") else None
    fixed_b = float(v["fixed_clear_width_mm"]) / 1000 if v.get("fixed_clear_width_mm") else None
    if not fixed_b:
        _space_ok(v, b_min, b_max, t, steps)
    h_wall_min = float(v["min_wall_height_mm"]) / 1000
    sz = P.Sizing(n=n, fb=fb, b_min=b_min, b_max=b_max, h_max=h_max, step=step, fixed_b=fixed_b, h_wall_min=h_wall_min)
    break_idx = [k for k, s in enumerate(st) if any(abs(s.ch - b) < 0.01 for b in breaks)]
    try:
        reaches, passes = P.plan_reaches(st, flow, sz, s_min, min_len, break_idx or None)
    except P.ProfileError as e:
        raise Infeasible(f"{str(e)[0].upper()}{str(e)[1:]}. Widen the space, allow more depth, allow a steeper bed or split the flow.",
                         steps) from e
    P.set_bed_levels(st, reaches, flow, sz)

    s_all = max(s_min, (st[0].top - st[-1].top) / L)
    if break_idx:
        how = (f"Reaches fixed by the engineer at Ch {', '.join(_f(b) for b in sorted(breaks))}. Each reach is sized for the "
               "flow at its lower end at its own bed gradient; sections never get smaller downstream.")
    else:
        how = (f"The width needed for the flow at each station (smallest clear width x wall height) at the overall bed "
               f"gradient 1 in {1 / s_all:.0f}, never narrower downstream; stretches of the same width form a reach; reaches "
               f"shorter than {min_len:g} m are merged into the next (wider) one. Each reach's width is then chosen again at "
               f"its own bed gradient for the flow at its lower end, until stable ({passes} passes).")
    steps.append(Step(title="Division into reaches", working=how + (" Width fixed by the engineer." if fixed_b else
                      f" Widths tried in {step * 1000:g} mm steps from {b_min:.2f} m to {b_max:.2f} m.")
                      + f" Along each reach the wall height varies: at every point at least the normal depth for the flow "
                      f"there plus the freeboard ({fb * 1000:g} mm), and not less than {h_wall_min * 1000:g} mm.",
                      result=f"{len(reaches)} reach{'es' if len(reaches) > 1 else ''}"))

    rres, sections = [], []
    hs_end = lambda r: st[r.i1].top - st[r.i1].bed
    for k, r in enumerate(reaches, 1):
        a, b = st[r.i0], st[r.i1]
        run = b.x - a.x
        z = r.size
        label = f"Reach {k}"
        g_txt = (f"ground falls {r.s_ground * run:.3f} m over {run:.1f} m (1 in {1 / r.s_ground:.0f})" if r.s_ground > 1e-9
                 else f"ground is flat or rises over {run:.1f} m")
        bed_txt = (f"bed follows the ground at 1 in {1 / r.s:.0f}" if r.s_ground >= s_min - 1e-12
                   else f"bed at the flattest allowed, 1 in {1 / r.s:.0f}")
        steps.append(Step(
            title=f"{label}: Ch {_f(a.ch)} to Ch {_f(b.ch)} ({run:.1f} m)", formula=MANNING,
            working=(f"Area draining to its lower end {r.area_ha:.3f} ha: Q = {C:g} x {i:g} x {r.area_ha:.3f} / 360 = {r.q:.4f} m3/s.\n"
                     f"Gradient: {g_txt}; {bed_txt}.\n"
                     + (f"Width b = {z.b:.2f} m (engineer)." if fixed_b else
                        f"Width b = {z.b:.2f} m: the smallest clear width x wall height for Q at this gradient"
                        + (", not narrower than the reach above." if k > 1 else "."))
                     + f" At the lower end: normal depth y = {r.y_end:.3f} m, wall needed {r.h_need_end:.3f} m, "
                     f"V = Q / (b x y) = {r.v:.2f} m/s; wall there {hs_end(r):.3f} m gives capacity {r.q_cap:.4f} m3/s "
                     f"({r.q_cap / r.q * 100 if r.q else 0:.0f}% of Q).\n"
                     f"Walls along the reach (from the bed levels): {r.h_min:.3f} to {r.h_max:.3f} m, average {r.h_avg:.3f} m."),
            result=f"{z.b:.2f} m clear; walls {r.h_min:.2f} to {r.h_max:.2f} m; bed 1 in {1 / r.s:.0f}; V = {r.v:.2f} m/s"))
        n_cross = sum(1 for c in crossings if (r.i0 == 0 or x_of(c) >= a.x - 1e-6) and (x_of(c) < b.x - 1e-6 or k == len(reaches)))
        sec = drain_params(v, z.b, r.h_avg, run, n_crossings=n_cross if v["cover"] == "crossings" else None,
                           height_label=f"{r.h_min:.2f}-{r.h_max:.2f}", name=f"{label}: {z.b:.2f} m drain")
        sections.append(dict(label=label, from_ch=a.ch, to_ch=b.ch, slope_one_in=round(1 / r.s, 1), q_design_m3s=r.q,
                             flow_depth_m=r.y_end, velocity_m_s=r.v, wall_height_min_mm=round(r.h_min * 1000),
                             wall_height_max_mm=round(r.h_max * 1000), section=sec))
        ch_hmax = next(s.ch for s in st[r.i0:r.i1 + 1] if abs(s.x - r.x_hmax) < 1e-9)
        rres.append(dict(label=label, from_ch=a.ch, to_ch=b.ch, q_design=r.q, clear_width_m=z.b, flow_depth_m=r.y_end,
                         wall_height_m=r.h_need_end, wall_height_max_m=r.h_max, ch_hmax=ch_hmax, velocity=r.v, capacity=r.q_cap,
                         overall_width_m=z.b + 2 * t, slope_one_in=1 / r.s))

    # bed levels and the levels table
    drops = [(s.ch, s.bed - s.bed_ds) for s in st if s.bed_ds is not None]
    rows = [["Chainage (m)", "Ground (m)", "Wall top (m)", "Bed (m)", "Wall height (m)", "Q (l/s)", "Remark"]]
    for s in st:
        bed = f"{s.bed:.3f}" if s.bed_ds is None else f"{s.bed:.3f} / {s.bed_ds:.3f}"
        hh = f"{s.top - s.bed:.3f}" if s.bed_ds is None else f"{s.top - s.bed:.3f} / {s.top - s.bed_ds:.3f}"
        rows.append([_f(s.ch) if s.surveyed else f"({_f(s.ch)})", f"{s.gl:.3f}", f"{s.top:.3f}", bed, hh,
                     f"{flow.q_before(s.x) * 1000:.0f}", "; ".join(s.labels)])
    deepest = max(rres, key=lambda r: r["wall_height_max_m"])
    bed_out = st[-1].bed
    steps.append(Step(
        title="Bed levels (longitudinal section)",
        working=("The bed is set as high as possible (least excavation), with a uniform gradient in each reach: at every point "
                 "the wall is at least the normal depth for the flow there plus the freeboard (checked every 5 m or closer). The bed may drop where a reach "
                 "starts and never rises." + (" Drops: " + "; ".join(f"{d:.3f} m at Ch {_f(c)}" for c, d in drops) + "." if drops else "")
                 + " Chainages in brackets are added points (levels interpolated)."),
        table=rows,
        result=f"Bed at the head {st[0].bed:.3f} m, at the outfall {bed_out:.3f} m; deepest wall {deepest['wall_height_max_m']:.3f} m at Ch {_f(deepest['ch_hmax'])}"))

    ob = v.get("outfall_bed_level_m")
    hfl = v.get("outfall_hfl_m")
    if ob is None:
        o_txt, o_res = "The receiving drain's bed level was not given.", "Not checked"
    else:
        d = bed_out - float(ob)
        o_txt = (f"Bed at the outfall {bed_out:.3f} m; receiving drain bed {float(ob):.3f} m: "
                 + (f"drop of {d:.3f} m into it." if d >= 0 else f"{-d:.3f} m BELOW it."))
        o_res = "Discharges by gravity" if d >= -1e-6 else "Cannot discharge by gravity"
    if hfl is not None:
        o_txt += (f" High flood level {float(hfl):.3f} m: the outfall is "
                  + ("above it." if bed_out >= float(hfl) else f"{float(hfl) - bed_out:.3f} m below it (backs up at high flood)."))
    steps.append(Step(title="Outfall check", working=o_txt, result=o_res))
    overall = max(r["overall_width_m"] for r in rres)
    steps.append(Step(title="Overall width", formula="b + 2 x wall thickness",
                      working=f"Widest section {overall - 2 * t:.3f} + 2 x {t:.3f} = {overall:.3f} m; space available "
                              f"{float(v['available_width_m']):.3f} m", result=f"{overall:.3f} m"))

    profile = [dict(chainage_m=s.ch, ground_level_m=round(s.gl, 3), top_level_m=round(s.top, 3), bed_level_m=s.bed,
                    bed_level_ds_m=s.bed_ds, label="; ".join(s.labels), surveyed=s.surveyed)
               for s in sorted(st, key=lambda s: s.ch)]
    params = DrainReachesParams.model_validate(dict(
        reaches=sections, profile=profile, flow="increasing" if inc else "decreasing",
        outfall_bed_level_m=float(ob) if ob is not None else None, outfall_hfl_m=float(hfl) if hfl is not None else None,
        crossings=[dict(chainage_m=c, length_m=float(v["crossing_length_m"])) for c in crossings],
        inflows=[dict(chainage_m=ch, area_ha=a, label=nm) for ch, a, nm in inflows])).model_dump(mode="json")
    results = dict(mode="levels", q_design=q_out, length_m=L, reaches=rres, available_width_m=float(v["available_width_m"]),
                   max_depth_m=h_max, fixed=bool(fixed_b), bed_outfall=bed_out,
                   outfall_bed=float(ob) if ob is not None else None, outfall_hfl=float(hfl) if hfl is not None else None,
                   max_survey_gap=(gap, ga.ch, gb.ch), overall_width_m=overall)
    table = [("Length", f"{L:.1f} m (Ch {_f(lo)} to {_f(hi)}), flowing towards Ch {_f(out_ch)}"),
             ("Design flow at the outfall", f"{q_out:.4f} m3/s ({q_out * 1000:.1f} l/s)")]
    for r in rres:
        table.append((f"{r['label']} (Ch {_f(r['from_ch'])}-{_f(r['to_ch'])})",
                      f"{r['clear_width_m']:.2f} m clear, walls {next(s['wall_height_min_mm'] for s in sections if s['label'] == r['label']) / 1000:.2f}"
                      f"-{r['wall_height_max_m']:.2f} m; Q {r['q_design'] * 1000:.0f} l/s; bed 1 in {r['slope_one_in']:.0f}; V {r['velocity']:.2f} m/s"))
    table.append(("Bed level at the outfall", f"{bed_out:.3f} m" + (f" (receiving drain bed {float(ob):.3f} m)" if ob is not None else "")))
    table.append(("Deepest wall", f"{deepest['wall_height_max_m']:.3f} m at Ch {_f(deepest['ch_hmax'])}"))
    table.append(("Overall width (widest reach)", f"{overall:.3f} m"))
    return Computed(params=params, steps=steps, results=results, table=table, template_id=DrainReaches.id)


# ---- universal checks (always on) --------------------------------------------------------------------------------
U = guard.universal


def _reaches(c) -> list[dict]:
    return c.r.get("reaches") or []


def _say(c, bad: list[tuple[dict, str]]) -> str | None:
    """One message for the reaches that fail a check."""
    if not bad:
        return None
    if len(bad) == 1 and not bad[0][0]["label"]:
        m = bad[0][1]
        return m[0].upper() + m[1:] + "."
    return "; ".join(f"{r['label']} (Ch {_f(r['from_ch'])}-{_f(r['to_ch'])}): {m}" for r, m in bad) + "."


def _at(r: dict) -> str:
    return f" at Ch {_f(r['ch_hmax'])}" if r.get("ch_hmax") is not None else ""


@U(TYPE_ID, "capacity", "stop", "The section does not carry the design flow.", "Manning capacity against the rational-method flow")
def _capacity(c):
    return _say(c, [(r, f"capacity {r['capacity'] * 1000:.1f} l/s is less than the design flow {r['q_design'] * 1000:.1f} l/s")
                    for r in _reaches(c) if r["capacity"] < r["q_design"] * (1 - 1e-6)])


@U(TYPE_ID, "fits_space", "stop", "The drain is wider than the space available.", "geometry")
def _fits_space(c):
    return _say(c, [(r, f"overall width {r['overall_width_m']:.3f} m exceeds the space available {c.r['available_width_m']:.3f} m")
                    for r in _reaches(c) if r["overall_width_m"] > c.r["available_width_m"] + 1e-6])


@U(TYPE_ID, "fits_depth", "stop", "The wall height exceeds the maximum allowed.", "geometry")
def _fits_depth(c):
    mx = c.r.get("max_depth_m")
    return mx and _say(c, [(r, f"wall height {r['wall_height_max_m']:.3f} m{_at(r)} exceeds the maximum {mx:.3f} m")
                           for r in _reaches(c) if r["wall_height_max_m"] > mx + 1e-6])


@U(TYPE_ID, "velocity_low", "warning", "Velocity at design flow is below the self-cleansing minimum: silt will settle.",
   "minimum velocity input")
def _v_low(c):
    lim = float(c.v["min_velocity_m_s"])
    return _say(c, [(r, f"velocity {r['velocity']:.2f} m/s is below {lim:g} m/s: silt will settle")
                    for r in _reaches(c) if r["velocity"] < lim])


@U(TYPE_ID, "velocity_high", "warning", "Velocity at design flow is above the maximum: the lining may erode.",
   "maximum velocity input")
def _v_high(c):
    lim = float(c.v["max_velocity_m_s"])
    return _say(c, [(r, f"velocity {r['velocity']:.2f} m/s is above {lim:g} m/s: the lining may erode")
                    for r in _reaches(c) if r["velocity"] > lim])


@U(TYPE_ID, "clear_width_min", "warning", "The clear width is under the narrowest allowed: hard to clean.", "maintenance")
def _cw_min(c):
    lim = float(c.v["min_clear_width_mm"]) / 1000
    return _say(c, [(r, f"clear width {r['clear_width_m']:.2f} m is under {lim:.2f} m: hard to clean")
                    for r in _reaches(c) if r["clear_width_m"] < lim - 1e-9])


U(TYPE_ID, "wall_buildable", "stop", "Walls thinner than 100 mm cannot be cast or built soundly.", "buildability")(
    lambda c: float(c.v["wall_thickness_mm"]) < 100)


@U(TYPE_ID, "mass_wall_ratio", "warning",
   "An unreinforced wall retaining earth is thin for its height (rule of thumb: thickness at least 0.4 x height).",
   "golden-set rule of thumb; structural check not done")
def _mass_wall(c):
    if c.v["wall_system"] == "rcc":
        return None
    t = float(c.v["wall_thickness_mm"])
    return _say(c, [(r, f"unreinforced wall {t:g} mm is under 0.4 x height ({0.4 * r['wall_height_max_m'] * 1000:.0f} mm{_at(r)})")
                    for r in _reaches(c) if t < 0.4 * r["wall_height_max_m"] * 1000 - 1e-6])


U(TYPE_ID, "no_freeboard", "warning", "No freeboard: the design flow fills the drain to the brim.", "hydraulics")(
    lambda c: float(c.v["freeboard_mm"]) == 0)
U(TYPE_ID, "rcc_base_thin", "warning", "An RCC base slab under 100 mm is hard to build with proper cover to steel.",
  "buildability")(
    lambda c: c.v["wall_system"] == "rcc" and c.v["base_layers"][0]["thickness_mm"] < 100)
U(TYPE_ID, "vehicular_cover_unreinforced", "stop", "A cover slab under vehicles must be reinforced.", "structural basics")(
    lambda c: c.v.get("cover_load") == "vehicular" and float(c.v.get("cover_slab_steel_kg_cum") or 0) <= 0)
U(TYPE_ID, "vehicular_cover_thin", "warning", "A cover slab under vehicles thinner than 150 mm needs a structural check.",
  "structural basics")(
    lambda c: c.v.get("cover_load") == "vehicular" and float(c.v.get("cover_slab_thickness_mm") or 0) < 150)


@U(TYPE_ID, "outfall_gravity", "stop", "The drain's bed at the outfall is below the receiving drain's bed: it cannot discharge by gravity.",
   "levels")
def _outfall_gravity(c):
    ob, bed = c.r.get("outfall_bed"), c.r.get("bed_outfall")
    if ob is None or bed is None or bed >= ob - 1e-6:
        return None
    return (f"The bed at the outfall ({bed:.3f} m) is {ob - bed:.3f} m below the receiving drain's bed ({ob:.3f} m): it cannot "
            "discharge by gravity. Raise the wall top above ground, use a wider and shallower section, allow a flatter "
            "minimum bed gradient, or choose another outfall.")


@U(TYPE_ID, "outfall_level_missing", "warning", "The receiving drain's bed level is not given: discharge at the outfall is not checked.",
   "levels")
def _outfall_missing(c):
    return c.r.get("mode") == "levels" and c.r.get("outfall_bed") is None


@U(TYPE_ID, "outfall_submerged", "warning", "The outfall is below the receiving drain's high flood level: water backs up at high flood.",
   "levels")
def _outfall_submerged(c):
    hfl, bed = c.r.get("outfall_hfl"), c.r.get("bed_outfall")
    if hfl is None or bed is None or bed >= hfl:
        return None
    return (f"The bed at the outfall ({bed:.3f} m) is {hfl - bed:.3f} m below the receiving drain's high flood level "
            f"({hfl:.3f} m): at high flood, water backs up into this drain.")


@U(TYPE_ID, "survey_spacing", "note", "Survey levels far apart: levels between them are interpolated.", "levels")
def _survey_spacing(c):
    g = c.r.get("max_survey_gap")
    if not g or g[0] <= 30:
        return None
    return (f"Survey levels up to {g[0]:.0f} m apart (Ch {_f(g[1])} to {_f(g[2])}): levels between them are interpolated. "
            "Check the ground there.")


U(TYPE_ID, "structural_not_calculated", "note",
  "Structural design of the walls, base and cover slab is not calculated: member sizes are engineer inputs. Verify before issue.",
  "scope of this version")(lambda c: True)


def _profile_parts(p) -> list[tuple[str, Any, str]]:
    if isinstance(p, DrainReachesParams):
        return [("rect_drain", r.section, "") for r in p.reaches]
    return [("rect_drain", p, "")]


register(DesignType(
    id=TYPE_ID, title="Storm-water drain", template=RectDrain, inputs=INPUTS, compute=compute,
    description=("Rectangular storm-water drain (open, covered at road crossings, or covered throughout; RCC, PCC or "
                 "masonry walls). From survey levels: flow building up along the length, reaches with their own sections, "
                 "bed levels, outfall check and longitudinal section. Without levels: one section at a uniform slope. "
                 "Design flow and sizes are calculated from the catchment, rainfall and gradient."),
    profile_parts=_profile_parts,
))
