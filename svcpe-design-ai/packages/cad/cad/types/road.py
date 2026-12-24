"""CC / BT / paver road: new, overlay or widening, on one of two bases:

- levels: from survey levels along the road: finished levels (minimum raise, maximum gradient, maximum levels at
  house plinths or gates), formation, cut and fill, longitudinal section.
- typical_section: one typical section at a constant height above ground (no levels survey).

Pavement layers are engineer inputs. Given traffic and subgrade CBR, the design traffic (msa / commercial vehicles)
and subgrade modulus are calculated, and the layers are compared with a pavement catalogue when a profile supplies
one (IRC:37 / IRC:SP:72 / IRC:58 / IRC:SP:62 tables are loaded from the documents, never assumed).
"""
from __future__ import annotations

from typing import Any

from .. import guard
from ..calc import pavement as PV
from ..calc import road_profile as RP
from ..calc.sheet import Step
from ..inputs import Column, Input
from ..templates.road_profile import RoadProfile
from ..templates.road_section import RoadSection
from . import Computed, DesignType, register

TYPE_ID = "road"

LEVELS = "design_basis == 'levels'"
TYPICAL = "design_basis != 'levels'"

INPUTS: list[Input] = [
    Input(id="design_basis", label="Design basis", group="Basis", kind="choice", tier="required",
          choices=["levels", "typical_section"],
          help=("levels: from survey levels along the road (finished levels, cut and fill, longitudinal section, "
                "checks against house plinth levels). typical_section: one section at a constant height above ground.")),
    Input(id="length_m", label="Road length", group="Extent and type", kind="number", tier="required", unit="m", min=1,
          max=50000, when=TYPICAL),
    Input(id="road_type", label="Surface", group="Extent and type", kind="choice", tier="required", choices=["cc", "bt", "paver"]),
    Input(id="work_type", label="Work", group="Extent and type", kind="choice", tier="required",
          choices=["new", "overlay", "widening"]),
    Input(id="width_m", label="Carriageway width (finished)", group="Extent and type", kind="number", tier="required",
          unit="m", min=1, max=30),

    Input(id="layers", label="Pavement layers, top to bottom", group="Pavement", kind="layers", tier="required",
          layer_flags=["between_cutoffs", "widening_only"],
          help="Name as on the drawing (e.g. 'M30 PCC pavement'), material and thickness. between_cutoffs: the layer "
               "sits between the cutoff walls. widening_only: laid only under the widened part."),
    Input(id="camber_pct", label="Camber / cross-fall", group="Pavement", kind="number", tier="required", unit="%",
          min=0, max=5),
    Input(id="top_above_gl_mm", label="Finished road level above existing ground", group="Pavement", kind="number",
          tier="required", unit="mm", min=0, max=1500, when=TYPICAL),

    Input(id="survey_levels", label="Existing levels along the road centre line", group="Levels", kind="table",
          tier="required", when=LEVELS, min_rows=2,
          columns=[Column(id="chainage_m", label="Chainage", kind="chainage", unit="m", min=-100000, max=100000),
                   Column(id="ground_level_m", label="Existing level", unit="m", min=-500, max=9000),
                   Column(id="remark", label="Remark", kind="text", required=False)],
          help="Levels on the existing road or ground along the centre line, e.g. every 10 to 30 m. Paste or import the survey file."),
    Input(id="existing_surface", label="The surveyed level is", group="Levels", kind="choice", tier="required",
          choices=["existing_road", "ground"], when=LEVELS,
          help="existing_road: an old road surface the new pavement goes over. ground: natural ground (new road)."),
    Input(id="min_raise_mm", label="Finished level above the existing, at least", group="Levels", kind="number",
          tier="required", unit="mm", min=0, max=2000, when=LEVELS,
          help="Usually the new pavement thickness for an overlay; less where the old surface is milled."),
    Input(id="max_gradient_one_in", label="Steepest gradient allowed (1 in N)", group="Levels", kind="number",
          tier="default", unit="1 in N", default=20, min=5, max=1000, when=LEVELS,
          help="Where the existing road changes grade faster, the finished level is raised to smooth it."),
    Input(id="max_levels", label="Maximum finished levels (house plinths, gates, bridge decks)", group="Levels",
          kind="table", tier="optional", when=LEVELS,
          columns=[Column(id="chainage_m", label="Chainage", kind="chainage", unit="m", min=-100000, max=100000),
                   Column(id="level_m", label="Maximum level", unit="m", min=-500, max=9000),
                   Column(id="label", label="What", kind="text", required=False)],
          help="Raising a road above house plinths floods the houses: give the plinth or gate levels the road must stay under."),

    Input(id="existing_width_m", label="Existing width kept", group="Existing road", kind="number", tier="required",
          unit="m", min=0.5, max=30, when="work_type == 'widening'"),
    Input(id="widening_side", label="Widening side", group="Existing road", kind="choice", tier="required",
          choices=["left", "right"], when="work_type == 'widening'"),
    Input(id="dismantle_existing_mm", label="Existing pavement dismantled before overlay", group="Existing road",
          kind="number", tier="optional", unit="mm", min=0, max=500, when="work_type == 'overlay'"),
    Input(id="existing_base_note", label="Existing layers retained under the new ones (label)", group="Existing road",
          kind="text", tier="optional", when="work_type == 'overlay'", help="e.g. 'Existing GSB & WMM retained'"),

    Input(id="cutoff_walls", label="Cutoff walls at the edges", group="Edges", kind="bool", tier="required",
          when="road_type == 'cc'"),
    Input(id="cutoff_spec", label="Cutoff wall material", group="Edges", kind="text", tier="required",
          when="cutoff_walls == True", help="e.g. 'CC 1:3:6 cutoff wall'"),
    Input(id="cutoff_width_mm", label="Cutoff wall width", group="Edges", kind="number", tier="required", unit="mm",
          min=50, max=600, when="cutoff_walls == True"),
    Input(id="cutoff_depth_mm", label="Cutoff wall depth below the full-width layers", group="Edges", kind="number",
          tier="required", unit="mm", min=50, max=1000, when="cutoff_walls == True"),
    Input(id="cutoff_bed_mm", label="Bed under each cutoff wall", group="Edges", kind="number", tier="optional",
          unit="mm", min=0, max=300, when="cutoff_walls == True"),
    Input(id="shoulder_width_m", label="Shoulder width (each side)", group="Edges", kind="number", tier="optional",
          unit="m", min=0.1, max=3),
    Input(id="shoulder_spec", label="Shoulder material (label)", group="Edges", kind="text", tier="required",
          when="shoulder_width_m is not None", help="e.g. 'Gravel shoulder'"),
    Input(id="shoulder_material", label="Shoulder material type", group="Edges", kind="choice", tier="required",
          choices=["gravel", "earth", "granular"], when="shoulder_width_m is not None"),
    Input(id="shoulder_thickness_mm", label="Shoulder thickness (average)", group="Edges", kind="number",
          tier="required", unit="mm", min=25, max=500, when="shoulder_width_m is not None"),

    Input(id="joint_spacing_m", label="Transverse contraction joint spacing", group="Joints and surface", kind="number",
          tier="required", unit="m", min=0.5, max=10, when="road_type == 'cc'"),
    Input(id="longitudinal_joints", label="Longitudinal joints", group="Joints and surface", kind="integer",
          tier="required", min=0, max=4, when="road_type == 'cc'"),
    Input(id="surface_items", label="Surface items per sqm", group="Joints and surface", kind="list", tier="optional",
          help="e.g. Vacuum dewatering, Prime coat, Tack coat"),

    Input(id="traffic_cvpd", label="Commercial vehicles per day (both directions, counted now)", group="Pavement design",
          kind="number", tier="optional", unit="CVPD", min=0, max=100000,
          help="With the subgrade CBR, the design traffic is calculated and the layers are compared with a pavement catalogue if one is loaded."),
    Input(id="traffic_growth_pct", label="Traffic growth rate", group="Pavement design", kind="number", tier="suggested",
          unit="%", min=0, max=15, when="traffic_cvpd is not None", suggestions={"typical municipal road": 5},
          suggestions_source="common assumption; confirm against the IRC code"),
    Input(id="design_life_yr", label="Design life", group="Pavement design", kind="number", tier="required", unit="years",
          min=1, max=50, when="traffic_cvpd is not None"),
    Input(id="years_to_opening", label="Years from the count to opening", group="Pavement design", kind="number",
          tier="default", unit="years", default=1, min=0, max=10, when="traffic_cvpd is not None"),
    Input(id="vdf", label="Vehicle damage factor", group="Pavement design", kind="number", tier="required", min=0, max=20,
          when="traffic_cvpd is not None and road_type == 'bt'", help="From an axle load survey, or the IRC:37 values."),
    Input(id="ldf", label="Lane distribution factor", group="Pavement design", kind="number", tier="required", min=0, max=1,
          when="traffic_cvpd is not None and road_type == 'bt'", help="Share of commercial vehicles on the design lane (IRC:37)."),
    Input(id="subgrade_cbr_pct", label="Subgrade CBR (soaked)", group="Pavement design", kind="number", tier="required",
          unit="%", min=1, max=100, when="traffic_cvpd is not None"),
]


def road_params(v: dict[str, Any]) -> dict:
    p: dict[str, Any] = dict(road_type=v["road_type"], width_m=float(v["width_m"]), layers=v["layers"],
                             top_above_gl_mm=float(v["top_above_gl_mm"]), camber_pct=float(v["camber_pct"]),
                             length_m=float(v["length_m"]), surface_items=v.get("surface_items") or [])
    if v["work_type"] == "widening":
        p["widening"] = dict(existing_width_m=float(v["existing_width_m"]), side=v["widening_side"])
    if v["work_type"] == "overlay":
        if v.get("dismantle_existing_mm"):
            p["dismantle_existing_mm"] = float(v["dismantle_existing_mm"])
        if v.get("existing_base_note"):
            p["existing_base_note"] = v["existing_base_note"]
    if v.get("cutoff_walls"):
        p["cutoff"] = dict(name=v["cutoff_spec"], width_mm=float(v["cutoff_width_mm"]), depth_mm=float(v["cutoff_depth_mm"]),
                           bed_mm=float(v.get("cutoff_bed_mm") or 0))
    if v.get("shoulder_width_m"):
        p["shoulder"] = dict(width_m=float(v["shoulder_width_m"]), thickness_mm=float(v["shoulder_thickness_mm"]),
                             name=v["shoulder_spec"], material=v["shoulder_material"])
    if v["road_type"] == "cc":
        p["joint_spacing_m"] = float(v["joint_spacing_m"])
        p["longitudinal_joints"] = int(v["longitudinal_joints"])
    return p


def _pavement_steps(v: dict[str, Any], results: dict, table: list) -> list[Step]:
    if v.get("traffic_cvpd") is None:
        return []
    a0, r = float(v["traffic_cvpd"]), float(v["traffic_growth_pct"]) / 100
    n, x, cbr = float(v["design_life_yr"]), float(v["years_to_opening"]), float(v["subgrade_cbr_pct"])
    cv = PV.cumulative_vehicles(a0, r, n, x)
    steps = [Step(title="Design traffic (commercial vehicles)",
                  formula="A = A0 (1 + r)^x;  N = 365 A [(1 + r)^n - 1] / r",
                  working=f"A0 = {a0:g} CVPD, r = {r * 100:g} %, x = {x:g} years to opening, n = {n:g} years",
                  result=f"{cv / 1e6:.3f} million commercial vehicles over the design life")]
    results.update(traffic_cv=cv, subgrade_cbr=cbr)
    if v["road_type"] == "bt":
        msa = PV.design_msa(a0, r, n, float(v["vdf"]), float(v["ldf"]), x)
        steps.append(Step(title="Design traffic (standard axles)", formula="N_sa = N x VDF x LDF / 10^6",
                          working=f"{cv:.0f} x {float(v['vdf']):g} x {float(v['ldf']):g} / 10^6", result=f"{msa:.2f} msa",
                          ref="IRC:37"))
        results["traffic_msa"] = msa
        table.append(("Design traffic", f"{msa:.2f} msa"))
    else:
        table.append(("Design traffic", f"{cv / 1e6:.3f} million commercial vehicles"))
    mr = PV.subgrade_modulus_mpa(cbr)
    steps.append(Step(title="Subgrade modulus", formula="M_R = 10 CBR (CBR <= 5 %); 17.6 CBR^0.64 (CBR > 5 %)",
                      working=f"CBR = {cbr:g} %", result=f"M_R = {mr:.1f} MPa", ref="IRC:37"))
    results["subgrade_mr"] = mr
    table.append(("Subgrade", f"CBR {cbr:g} %, M_R {mr:.1f} MPa"))
    return steps


def compute(v: dict[str, Any]) -> Computed:
    if v.get("design_basis") == "levels":
        return by_levels(v)
    return typical(v)


def by_levels(v: dict[str, Any]) -> Computed:
    from . import Infeasible
    layers = v["layers"]
    total = sum(L["thickness_mm"] for L in layers if not L.get("widening_only")) / 1000
    min_raise = float(v["min_raise_mm"]) / 1000
    g = 1 / float(v["max_gradient_one_in"])
    levels = [(float(r["chainage_m"]), float(r["ground_level_m"]), r.get("remark") or "") for r in v["survey_levels"]]
    caps = [(float(r["chainage_m"]), float(r["level_m"]), r.get("label") or "") for r in (v.get("max_levels") or [])]
    steps: list[Step] = []
    try:
        pts = RP.stations(levels, caps)
    except RP.RoadProfileError as e:
        raise Infeasible(f"Survey: {e}.", steps) from e
    L = pts[-1].ch - pts[0].ch
    if L <= 0:
        raise Infeasible("The survey levels must cover a length of road (at least two different chainages).", steps)
    road = v["existing_surface"] == "existing_road"
    steps.append(Step(title="Survey", working=f"{len(levels)} levels on the {'existing road' if road else 'ground'} from "
                      f"Ch {pts[0].ch:g} to Ch {pts[-1].ch:g}" + (f"; {len(caps)} maximum levels given" if caps else ""),
                      result=f"Length {L:.1f} m"))
    problems = RP.finished_levels(pts, min_raise, g)
    gs = RP.grades(pts)
    raised = [p.finished - p.existing for p in pts]
    steps.append(Step(
        title="Finished levels",
        working=(f"Lowest profile at least {min_raise * 1000:g} mm above the existing level everywhere, with no gradient "
                 f"steeper than 1 in {1 / g:g}: where the existing road changes grade faster, the finished level is raised "
                 "to smooth it. Levels rounded up to the millimetre."),
        result=f"Raise {min(raised):.3f} to {max(raised):.3f} m; steepest gradient 1 in {1 / max(max(abs(x) for x in gs), 1e-9):.0f}"))
    d = total
    cut = [max(0.0, p.existing - (p.finished - d)) for p in pts]
    fill = [max(0.0, (p.finished - d) - p.existing) for p in pts]
    rows = [["Chainage (m)", "Existing (m)", "Finished (m)", "Raise (m)", "Formation (m)",
             "Profile corr. (m)" if road else "Fill (m)", "Milling (m)" if road else "Cut (m)", "Remark"]]
    for p, c, f in zip(pts, cut, fill):
        rows.append([f"{p.ch:g}" if p.surveyed else f"({p.ch:g})", f"{p.existing:.3f}", f"{p.finished:.3f}",
                     f"{p.finished - p.existing:.3f}", f"{p.finished - d:.3f}", f"{f:.3f}", f"{c:.3f}",
                     "; ".join(p.labels + ([f"max {p.cap:.3f}"] if p.cap is not None else []))])
    steps.append(Step(title="Levels along the road", formula="Formation = finished level - pavement thickness",
                      working=f"Pavement thickness {d * 1000:g} mm. " + (
                          "Over the old road: a formation above the old surface needs a profile correction course; below it, milling."
                          if road else "Formation below the ground is box cutting; above it, filling."), table=rows,
                      result=f"Largest {'correction' if road else 'fill'} {max(fill):.3f} m, largest {'milling' if road else 'cut'} {max(cut):.3f} m"))
    results = dict(mode="levels", length_m=L, total_mm=d * 1000, top_material=layers[0]["material"],
                   top_mm=layers[0]["thickness_mm"], raise_min=min(raised), raise_max=max(raised), cap_problems=problems,
                   max_fill=max(fill), max_cut=max(cut), existing_is_road=road)
    table = [("Length", f"{L:.1f} m (Ch {pts[0].ch:g} to {pts[-1].ch:g})"), ("Pavement thickness", f"{d * 1000:g} mm"),
             ("Finished level above existing", f"{min(raised):.3f} to {max(raised):.3f} m"),
             ("Carriageway", f"{float(v['width_m']):g} m")]
    steps += _pavement_steps(v, results, table)
    sec = road_params(v | {"length_m": L, "top_above_gl_mm": min_raise * 1000})
    params = dict(section=sec, formation_depth_mm=d * 1000, existing_is_road=road,
                  earthwork_width_m=float(v["width_m"]) + (2 * float(v["shoulder_width_m"]) if v.get("shoulder_width_m") else 0),
                  profile=[dict(chainage_m=p.ch, existing_level_m=p.existing, finished_level_m=p.finished,
                                label="; ".join(p.labels), surveyed=p.surveyed, max_level_m=p.cap) for p in pts])
    return Computed(params=params, steps=steps, results=results, table=table, template_id=RoadProfile.id)


def typical(v: dict[str, Any]) -> Computed:
    layers = v["layers"]
    total = sum(L["thickness_mm"] for L in layers)
    stack = " + ".join(f"{L['thickness_mm']:g} ({L['name']})" for L in layers)
    steps = [Step(title="Pavement build-up", formula="Total thickness = sum of the layers",
                  working=stack, result=f"{total:g} mm",
                  ref="Layers are engineer inputs; pavement design from traffic and subgrade comes in a later version"),
             Step(title="Formation below finished level", working=f"{total:g} mm below finished level; finished level "
                  f"{float(v['top_above_gl_mm']):g} mm above existing ground",
                  result=f"Formation {total - float(v['top_above_gl_mm']):g} mm below existing ground"
                  if total >= float(v["top_above_gl_mm"]) else f"Formation {float(v['top_above_gl_mm']) - total:g} mm above existing ground (fill)")]
    results = dict(mode="typical", total_mm=total, top_material=layers[0]["material"], top_mm=layers[0]["thickness_mm"])
    table = [("Pavement thickness", f"{total:g} mm"), ("Carriageway", f"{float(v['width_m']):g} m x {float(v['length_m']):g} m")]
    steps += _pavement_steps(v, results, table)
    return Computed(params=road_params(v), steps=steps, results=results, table=table)


# ---- universal checks --------------------------------------------------------------------------------------------
U = guard.universal

U(TYPE_ID, "cc_surface", "stop", "A CC road needs a concrete top layer.", "definition")(
    lambda c: c.v["road_type"] == "cc" and c.v["layers"][0]["material"] != "concrete")
U(TYPE_ID, "bt_surface", "stop", "A BT road needs a bituminous top layer.", "definition")(
    lambda c: c.v["road_type"] == "bt" and c.v["layers"][0]["material"] != "bituminous")
U(TYPE_ID, "bt_base", "stop", "Bituminous surfacing needs a granular or bound base under it.", "pavement basics")(
    lambda c: c.v["road_type"] == "bt" and not c.v.get("existing_base_note")
    and not any(L["material"] in ("granular", "concrete", "lean_concrete") for L in c.v["layers"][1:]))
U(TYPE_ID, "cc_buildable", "stop", "A concrete pavement thinner than 75 mm cannot be placed and compacted as a slab.",
  "buildability")(
    lambda c: c.v["road_type"] == "cc" and c.v["layers"][0]["thickness_mm"] < 75)
U(TYPE_ID, "no_crossfall", "warning", "No camber or cross-fall: water will stand on the road.", "drainage basics")(
    lambda c: float(c.v["camber_pct"]) == 0)
U(TYPE_ID, "widening_narrower", "stop", "The finished width must be wider than the existing road being widened.",
  "geometry")(
    lambda c: c.v["work_type"] == "widening" and float(c.v["existing_width_m"]) >= float(c.v["width_m"]) - 1e-9)
U(TYPE_ID, "widening_strip_narrow", "warning",
  "The widening strip is under 0.6 m: too narrow to lay and compact the new layers properly.", "buildability")(
    lambda c: c.v["work_type"] == "widening" and 0 < float(c.v["width_m"]) - float(c.v["existing_width_m"]) < 0.6)


@U(TYPE_ID, "above_max_level", "stop",
   "The finished road would be above a maximum level the engineer gave (house plinth, gate): it would flood them.", "levels")
def _above_max(c):
    probs = c.r.get("cap_problems") or []
    return ("; ".join(probs) + ". Lower the minimum raise (mill the old surface), allow a steeper gradient, or provide "
            "drainage and steps at those properties.") if probs else None


@U(TYPE_ID, "overlay_thinner_than_raise", "note",
   "The raise above the old road exceeds the new layers in places: a profile correction course is measured.", "levels")
def _profile_correction(c):
    if c.r.get("mode") == "levels" and c.r.get("existing_is_road") and c.r.get("max_fill", 0) > 0.0005:
        return f"Raise exceeds the new layers by up to {c.r['max_fill'] * 1000:.0f} mm: a profile correction course is measured."
    return None


@U(TYPE_ID, "pavement_not_designed", "note",
   "Pavement thickness is not checked against a pavement catalogue: the layers are engineer inputs.", "scope of this version")
def _not_designed(c):
    if c.r.get("catalogue_checked"):
        return None
    if c.r.get("traffic_cv") is not None:
        return ("Design traffic and subgrade modulus are calculated, but no pavement catalogue is loaded (IRC:37 / IRC:SP:72 "
                "/ IRC:58 / IRC:SP:62): compare the layers with the catalogue for this traffic and CBR.")
    return "Pavement thickness is not calculated from traffic and subgrade: the layers are engineer inputs."


def _catalogue(profiles: list[str], c) -> list:
    """Compare the layers with a pavement catalogue that an active profile supplies (warning if thinner)."""
    rows = guard.profile_tables(profiles, "pavement_catalogue")
    if not rows or c.r.get("traffic_cv") is None:
        return []
    rt = c.v["road_type"]
    traffic = c.r.get("traffic_msa") if rt == "bt" else c.r["traffic_cv"] / 1e6
    hit = PV.catalogue_minimum(rows, rt, traffic, c.r["subgrade_cbr"])
    if hit is None:
        return [guard.Flag(id=f"{rows[0]['profile']}.catalogue_no_row", layer="profile", level="warning", profile=rows[0]["profile"],
                           message=f"No row of the pavement catalogue covers this traffic ({traffic:.2f}) and CBR {c.r['subgrade_cbr']:g} %.",
                           source=rows[0].get("source", ""))]
    c.r["catalogue_checked"] = True
    out = []
    if c.r["total_mm"] < hit["min_total_mm"] - 1e-6:
        out.append(guard.Flag(id=f"{hit['profile']}.catalogue_total", layer="profile", level="warning", profile=hit["profile"],
                              message=f"Pavement {c.r['total_mm']:g} mm is thinner than the catalogue's {hit['min_total_mm']:g} mm "
                                      f"for this traffic and CBR.", source=hit.get("source", "")))
    if hit.get("min_surface_mm") and c.r["top_mm"] < hit["min_surface_mm"] - 1e-6:
        out.append(guard.Flag(id=f"{hit['profile']}.catalogue_surface", layer="profile", level="warning", profile=hit["profile"],
                              message=f"Top layer {c.r['top_mm']:g} mm is thinner than the catalogue's {hit['min_surface_mm']:g} mm.",
                              source=hit.get("source", "")))
    return out


register(DesignType(
    id=TYPE_ID, title="Road (CC / BT / paver)", template=RoadSection, inputs=INPUTS, compute=compute,
    description=("CC, BT or paver road: new, overlay or widening, with optional cutoff walls, shoulders and joints. "
                 "From survey levels: finished levels within a maximum gradient, kept under house plinth levels, with "
                 "cut/fill and a longitudinal section; without levels: one typical section. The engineer gives the "
                 "pavement layers; design traffic and subgrade modulus are calculated when traffic and CBR are given."),
    profile_parts=lambda p: [("road_section", getattr(p, "section", p), "")],
    profile_check=_catalogue,
))
