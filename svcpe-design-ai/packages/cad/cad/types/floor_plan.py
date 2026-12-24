"""Building floor plans from a plot, the bye-law limits the engineer gives and a room layout.

The layout is a table of rooms as wall centre-line rectangles (x from the plot's left boundary, y from its front
boundary on the road). The assistant may propose it from the brief; it is a suggestion the engineer confirms.
The engine snaps it to the grid, places doors and windows, and checks it: overlaps, setbacks, access from the
entrance to every room, stairs above each other, wet areas stacked, light and air, the brief's rooms and sizes,
coverage, FAR and height. Minimum room sizes are the engineer's (or a profile's); no building code is built in.
"""
from __future__ import annotations

from typing import Any

from shapely.geometry import box

from .. import guard
from ..calc import plan as PL
from ..calc.sheet import Step
from ..inputs import Column, Input
from ..templates.floor_plan import FloorPlan, floor_name
from . import Computed, DesignType, Infeasible, register

TYPE_ID = "floor_plan"

INPUTS: list[Input] = [
    Input(id="building_use", label="Building (for the drawing titles)", group="Plot", kind="text", tier="required",
          help="e.g. 'Residential building', 'Ward office', 'Anganwadi centre'"),
    Input(id="plot_width_m", label="Plot width along the road", group="Plot", kind="number", tier="required", unit="m", min=3, max=500),
    Input(id="plot_depth_m", label="Plot depth away from the road", group="Plot", kind="number", tier="required", unit="m", min=3, max=500),
    Input(id="road_width_m", label="Width of the road in front", group="Plot", kind="number", tier="optional", unit="m", min=1, max=100),
    Input(id="front_faces", label="The road side of the plot faces", group="Plot", kind="choice", tier="optional",
          choices=["north", "south", "east", "west"], help="For the north arrow on the site plan."),

    Input(id="setback_front_m", label="Front setback", group="Bye-law limits", kind="number", tier="required", unit="m", min=0, max=50,
          help="From the local building rules for this plot size and road width."),
    Input(id="setback_rear_m", label="Rear setback", group="Bye-law limits", kind="number", tier="required", unit="m", min=0, max=50),
    Input(id="setback_left_m", label="Left side setback", group="Bye-law limits", kind="number", tier="required", unit="m", min=0, max=50),
    Input(id="setback_right_m", label="Right side setback", group="Bye-law limits", kind="number", tier="required", unit="m", min=0, max=50),
    Input(id="max_coverage_pct", label="Maximum ground coverage", group="Bye-law limits", kind="number", tier="optional", unit="%", min=1, max=100),
    Input(id="max_far", label="Maximum FAR", group="Bye-law limits", kind="number", tier="optional", min=0.1, max=20),
    Input(id="max_height_m", label="Maximum building height", group="Bye-law limits", kind="number", tier="optional", unit="m", min=3, max=200),

    Input(id="floors", label="Number of floors (ground = 1)", group="Building", kind="integer", tier="required", min=1, max=10),
    Input(id="floor_height_m", label="Floor to floor height", group="Building", kind="number", tier="required", unit="m", min=2.4, max=6),
    Input(id="wall_ext_mm", label="Outside wall thickness", group="Building", kind="number", tier="required", unit="mm", min=75, max=600),
    Input(id="wall_int_mm", label="Inside wall thickness", group="Building", kind="number", tier="required", unit="mm", min=75, max=450),
    Input(id="grid_m", label="Layout grid", group="Building", kind="number", tier="default", unit="m", default=0.05, min=0.01, max=0.6,
          help="Room edges are rounded to this grid."),
    Input(id="snap_tolerance_m", label="Join room edges closer than", group="Building", kind="number", tier="default", unit="m",
          default=0.15, min=0, max=0.5, help="Edges this close are made one wall line (closes slivers and small overlaps)."),

    Input(id="door_main_m", label="Main door width", group="Doors and windows", kind="number", tier="default", unit="m", default=1.0, min=0.7, max=3),
    Input(id="door_room_m", label="Room door width", group="Doors and windows", kind="number", tier="default", unit="m", default=0.9, min=0.6, max=2),
    Input(id="door_small_m", label="Toilet, bath and store door width", group="Doors and windows", kind="number", tier="default",
          unit="m", default=0.75, min=0.5, max=1.5),
    Input(id="door_height_m", label="Door height", group="Doors and windows", kind="number", tier="default", unit="m", default=2.1, min=1.8, max=3),
    Input(id="window_height_m", label="Window height", group="Doors and windows", kind="number", tier="default", unit="m", default=1.2, min=0.45, max=3),
    Input(id="window_floor_ratio", label="Window area as a share of floor area (habitable rooms)", group="Doors and windows",
          kind="number", tier="suggested", min=0.05, max=0.5,
          suggestions={"lighting of habitable rooms, typical rule": 0.1},
          suggestions_source="common rule; confirm against NBC Part 4 / the local building rules"),

    Input(id="programme", label="Rooms in the brief", group="Rooms", kind="table", tier="optional",
          columns=[Column(id="name", label="Room", kind="text"),
                   Column(id="floor", label="Floor", required=False, min=0, max=20),
                   Column(id="min_area_sqm", label="Area at least", unit="sqm", required=False, min=0, max=2000),
                   Column(id="min_width_m", label="Width at least", unit="m", required=False, min=0, max=100)],
          help="What the client asked for. The layout is checked against it."),
    Input(id="rooms", label="Room layout", group="Rooms", kind="table", tier="required", min_rows=1,
          columns=[Column(id="name", label="Room", kind="text"),
                   Column(id="kind", label="Kind", kind="text", choices=PL.KINDS),
                   Column(id="floor", label="Floor (0 = ground)", min=0, max=20),
                   Column(id="x_m", label="x from left boundary", unit="m", min=0, max=500),
                   Column(id="y_m", label="y from front boundary", unit="m", min=0, max=500),
                   Column(id="w_m", label="Width (x)", unit="m", min=0.5, max=200),
                   Column(id="d_m", label="Depth (y)", unit="m", min=0.5, max=200),
                   Column(id="door_to", label="Opens into", kind="text", required=False)],
          help=("Rooms as wall centre-line rectangles; names unique. 'Opens into': another room's name or 'outside' "
                "(several separated by commas); left blank, doors are placed to the passage, lobby, living or dining room. "
                "Stairs: a room of kind stair at the same place on every floor it serves.")),
    Input(id="room_minimums", label="Minimum room sizes", group="Rooms", kind="table", tier="optional",
          columns=[Column(id="kind", label="Kind", kind="text", choices=PL.KINDS),
                   Column(id="min_area_sqm", label="Area at least", unit="sqm", required=False, min=0, max=500),
                   Column(id="min_width_m", label="Width at least", unit="m", required=False, min=0, max=50)],
          help="From the local building rules (clear sizes). An active profile may add its own."),
]


def _rules(v: dict[str, Any]) -> PL.Rules:
    return PL.Rules(t_ext_mm=float(v["wall_ext_mm"]), t_int_mm=float(v["wall_int_mm"]), door_main_m=float(v["door_main_m"]),
                    door_room_m=float(v["door_room_m"]), door_small_m=float(v["door_small_m"]), door_h_m=float(v["door_height_m"]),
                    window_h_m=float(v["window_height_m"]), window_ratio=float(v["window_floor_ratio"]))


def _f(x: float) -> str:
    return f"{x:.2f}"


def compute(v: dict[str, Any]) -> Computed:
    steps: list[Step] = []
    W, D = float(v["plot_width_m"]), float(v["plot_depth_m"])
    sf, sr, sl, sR = (float(v[k]) for k in ("setback_front_m", "setback_rear_m", "setback_left_m", "setback_right_m"))
    bw, bd = W - sl - sR, D - sf - sr
    steps.append(Step(title="Plot and buildable area", formula="Buildable = plot less the setbacks",
                      working=f"({W:g} - {sl:g} - {sR:g}) x ({D:g} - {sf:g} - {sr:g})",
                      result=f"{bw:.2f} m x {bd:.2f} m = {max(bw, 0) * max(bd, 0):.2f} sqm" if bw > 0 and bd > 0 else "No buildable area"))
    if bw <= 0 or bd <= 0:
        raise Infeasible("The setbacks leave no buildable area on this plot.", steps)
    raw = v["rooms"]
    names = [str(r["name"]).strip() for r in raw]
    dup = sorted({n for n in names if names.count(n) > 1})
    if dup:
        raise Infeasible(f"Room names must be unique: {', '.join(dup)} repeated (number them, e.g. Bedroom 1, Bedroom 2).", steps)
    n_fl = int(v["floors"])
    rooms = [PL.Room(n, r["kind"], int(r["floor"]), float(r["x_m"]), float(r["y_m"]), float(r["w_m"]), float(r["d_m"]),
                     r.get("door_to") or "") for n, r in zip(names, raw)]
    bad = sorted({r.floor for r in rooms if r.floor >= n_fl})
    empty = [f for f in range(n_fl) if not any(r.floor == f for r in rooms)]
    if bad or empty:
        raise Infeasible(("Rooms on floors beyond the number of floors: " + ", ".join(map(str, bad)) + ". " if bad else "")
                         + (f"No rooms on {', '.join(floor_name(f).lower() for f in empty)}." if empty else ""), steps)
    rooms, moves = PL.snap(rooms, float(v["grid_m"]), float(v["snap_tolerance_m"]))
    small = [r.name for r in rooms if r.w <= 0.3 or r.d <= 0.3]
    if small:
        raise Infeasible(f"After joining close edges, {', '.join(small)} collapse to nothing: check their sizes.", steps)
    steps.append(Step(title="Layout on the grid",
                      working=(f"Edges rounded to {float(v['grid_m']):g} m; edges within {float(v['snap_tolerance_m']):g} m "
                               "joined into one wall line."),
                      result=("; ".join(moves) if moves else "No room moved")))
    rules = _rules(v)
    lay = PL.openings(rooms, rules)
    feet = {f: PL.footprint(rooms, f) for f in range(n_fl)}
    clear = {r.name: PL.clear_size(r, feet[r.floor], rules) for r in rooms}
    tab = [["Floor", "Room", "Kind", "Centre lines (m)", "Clear size (m)", "Clear area (sqm)"]]
    for r in sorted(rooms, key=lambda r: (r.floor, r.y, r.x)):
        cw, cd = clear[r.name]
        tab.append([str(r.floor), r.name, r.kind, f"{_f(r.w)} x {_f(r.d)} at ({_f(r.x)}, {_f(r.y)})", f"{_f(cw)} x {_f(cd)}", f"{cw * cd:.2f}"])
    steps.append(Step(title="Rooms", formula="Clear size = centre-line size less half of each wall",
                      working=f"Outside walls {rules.t_ext_mm:g} mm, inside walls {rules.t_int_mm:g} mm", table=tab,
                      result=f"{len(rooms)} rooms on {n_fl} floor{'s' if n_fl > 1 else ''}"))
    otab = [["Floor", "Room", "Opening", "Into", "Width (m)"]]
    for o in lay.openings:
        otab.append([str(o.floor), o.room, o.kind.replace("_", " "), o.to, f"{o.width:.2f}"])
    steps.append(Step(title="Doors and windows",
                      working=("Doors where the layout says, otherwise to the passage, lobby, living or dining room; "
                               "circulation spaces open into each other; main door on the road side unless given. "
                               f"Windows on outside walls of habitable rooms for {rules.window_ratio:g} x the clear floor area "
                               f"at {rules.window_h_m:g} m high; ventilators {rules.vent_w_m:g} x {rules.vent_h_m:g} m in toilets and baths."),
                      table=otab, result=f"{sum(o.kind in ('door', 'main_door') for o in lay.openings)} doors, "
                                         f"{sum(o.kind == 'window' for o in lay.openings)} windows, "
                                         f"{sum(o.kind == 'ventilator' for o in lay.openings)} ventilators"))
    # areas
    plot = W * D
    per = {f: PL.built_up(feet[f], rules.t_ext_mm) for f in range(n_fl)}
    total = sum(per.values())
    cov = per[0] / plot * 100
    far = total / plot
    height = n_fl * float(v["floor_height_m"])
    atab = [["Item", "Area (sqm)"], ["Plot", f"{plot:.2f}"]] + [[f"Built-up, {floor_name(f).lower()}", f"{a:.2f}"] for f, a in per.items()]
    atab += [["Built-up, total", f"{total:.2f}"],
             ["Carpet (clear room areas)", f"{sum(cw * cd for cw, cd in clear.values()):.2f}"]]
    steps.append(Step(title="Area statement", formula="Built-up = outer face of the outside walls; coverage = ground floor / plot; FAR = total / plot",
                      table=atab, result=f"Coverage {cov:.1f} %, FAR {far:.2f}, height {height:.2f} m ({n_fl} x {float(v['floor_height_m']):g} m)"))
    # checks the universal rules read
    env = box(sl, sf, W - sR, D - sr)
    by_name = {r.name: r for r in rooms}
    prog_missing, prog_small = [], []
    for p in v.get("programme") or []:
        r = by_name.get(str(p["name"]).strip())
        if r is None:
            prog_missing.append(str(p["name"]))
            continue
        cw, cd = clear[r.name]
        if p.get("floor") is not None and int(p["floor"]) != r.floor:
            prog_small.append(f"{r.name} is on floor {r.floor}, the brief says floor {int(p['floor'])}")
        if p.get("min_area_sqm") and cw * cd < float(p["min_area_sqm"]) - 1e-6:
            prog_small.append(f"{r.name} {cw * cd:.2f} sqm, the brief asks {float(p['min_area_sqm']):g} sqm")
        if p.get("min_width_m") and min(cw, cd) < float(p["min_width_m"]) - 1e-6:
            prog_small.append(f"{r.name} {min(cw, cd):.2f} m wide, the brief asks {float(p['min_width_m']):g} m")
    results = dict(
        overlaps=PL.overlaps(rooms), outside=PL.outside_envelope(rooms, env, rules.t_ext_mm), layout_problems=lay.problems,
        no_access=PL.access(rooms, lay.openings), stairs=PL.stairs_aligned(rooms) if n_fl > 1 else [],
        wet=PL.wet_stacked(rooms), light=lay.warnings, programme_missing=prog_missing, programme_small=prog_small,
        coverage_pct=cov, far=far, height_m=height, total_sqm=total,
        rooms=[dict(name=r.name, kind=r.kind, floor=r.floor, clear_w=clear[r.name][0], clear_d=clear[r.name][1]) for r in rooms])
    params = dict(title=str(v["building_use"]), plot_width_m=W, plot_depth_m=D, setback_front_m=sf, setback_rear_m=sr,
                  setback_left_m=sl, setback_right_m=sR, road_width_m=v.get("road_width_m"), front_faces=v.get("front_faces"),
                  floor_height_m=float(v["floor_height_m"]), t_ext_mm=rules.t_ext_mm, t_int_mm=rules.t_int_mm,
                  door_h_m=rules.door_h_m,
                  rooms=[dict(name=r.name, kind=r.kind, floor=r.floor, x=r.x, y=r.y, w=r.w, d=r.d,
                              clear_w=round(clear[r.name][0], 3), clear_d=round(clear[r.name][1], 3)) for r in rooms],
                  openings=[dict(floor=o.floor, kind=o.kind, p1=o.p1, p2=o.p2, wall_mm=o.wall_mm, into=o.into, room=o.room,
                                 to=o.to, height_m=o.height_m) for o in lay.openings])
    table = [("Plot", f"{W:g} x {D:g} m ({plot:.1f} sqm)"), ("Floors", f"{n_fl} ({height:.2f} m)"),
             ("Built-up", f"{total:.1f} sqm"), ("Coverage / FAR", f"{cov:.1f} % / {far:.2f}"), ("Rooms", str(len(rooms)))]
    return Computed(params=params, steps=steps, results=results, table=table)


def _join(xs: list[str]) -> str | None:
    return "; ".join(xs) if xs else None


U = guard.universal
U(TYPE_ID, "rooms_overlap", "stop", "Rooms overlap.", "geometry")(lambda c: _join(c.r["overlaps"]))
U(TYPE_ID, "beyond_setbacks", "stop", "The building goes beyond the setback lines.", "bye-law limits given")(
    lambda c: _join(c.r["outside"]))
U(TYPE_ID, "doors", "stop", "Doors cannot be placed as the layout says.", "layout")(lambda c: _join(c.r["layout_problems"]))
U(TYPE_ID, "no_access", "stop", "Rooms cannot be reached from the entrance.", "layout")(
    lambda c: ("Not reachable through doors and stairs: " + ", ".join(c.r["no_access"])) if c.r["no_access"] else None)
U(TYPE_ID, "stairs", "stop", "Floors are not connected by stairs above each other.", "layout")(lambda c: _join(c.r["stairs"]))
U(TYPE_ID, "coverage", "stop", "Ground coverage is over the limit given.", "bye-law limits given")(
    lambda c: (f"Coverage {c.r['coverage_pct']:.1f} % > {float(c.v['max_coverage_pct']):g} %")
    if c.v.get("max_coverage_pct") is not None and c.r["coverage_pct"] > float(c.v["max_coverage_pct"]) + 1e-6 else None)
U(TYPE_ID, "far", "stop", "FAR is over the limit given.", "bye-law limits given")(
    lambda c: (f"FAR {c.r['far']:.2f} > {float(c.v['max_far']):g}")
    if c.v.get("max_far") is not None and c.r["far"] > float(c.v["max_far"]) + 1e-6 else None)
U(TYPE_ID, "height", "stop", "The building is taller than the limit given.", "bye-law limits given")(
    lambda c: (f"Height {c.r['height_m']:.2f} m > {float(c.v['max_height_m']):g} m")
    if c.v.get("max_height_m") is not None and c.r["height_m"] > float(c.v["max_height_m"]) + 1e-6 else None)
U(TYPE_ID, "light_air", "warning", "Rooms short of natural light and air.", "planning basics")(lambda c: _join(c.r["light"]))
U(TYPE_ID, "wet_stacking", "warning", "Toilets or kitchens not above wet areas below.", "planning basics")(lambda c: _join(c.r["wet"]))
U(TYPE_ID, "brief_missing", "warning", "Rooms in the brief are missing from the layout.", "brief")(
    lambda c: ("Missing: " + ", ".join(c.r["programme_missing"])) if c.r["programme_missing"] else None)
U(TYPE_ID, "brief_sizes", "warning", "Rooms smaller than, or on another floor than, the brief.", "brief")(
    lambda c: _join(c.r["programme_small"]))


@U(TYPE_ID, "room_minimums", "warning", "Rooms under the minimum sizes given.", "minimum sizes given")
def _minimums(c):
    return _join(_under(c.v.get("room_minimums") or [], c.r["rooms"]))


U(TYPE_ID, "structure_not_designed", "note",
  "Walls, doors and windows are planned; columns, beams, footings and slabs are not designed: structural design by the engineer.",
  "scope of this version")(lambda c: True)


def _under(mins: list[dict], rooms: list[dict]) -> list[str]:
    out = []
    for m in mins:
        for r in rooms:
            if r["kind"] != m["kind"]:
                continue
            a, w = r["clear_w"] * r["clear_d"], min(r["clear_w"], r["clear_d"])
            if m.get("min_area_sqm") and a < float(m["min_area_sqm"]) - 1e-6:
                out.append(f"{r['name']} {a:.2f} sqm < {float(m['min_area_sqm']):g} sqm")
            if m.get("min_width_m") and w < float(m["min_width_m"]) - 1e-6:
                out.append(f"{r['name']} {w:.2f} m wide < {float(m['min_width_m']):g} m")
    return out


def _profile_minimums(profiles: list[str], c) -> list:
    out = []
    for n in profiles:
        rows = guard.profile_tables([n], "room_minimums")
        msgs = _under(rows, c.r["rooms"])
        if msgs:
            out.append(guard.Flag(id=f"{n}.room_minimums", layer="profile", level="warning", profile=n,
                                  message="Under the profile's minimum room sizes: " + "; ".join(msgs),
                                  source=rows[0].get("source", "")))
    return out


register(DesignType(
    id=TYPE_ID, title="Building floor plans", template=FloorPlan, inputs=INPUTS, compute=compute,
    description=("Site plan and floor plans of a building from the plot, the setbacks and limits the engineer gives, and "
                 "a room layout (rectangles on wall centre lines; the assistant may propose it for the engineer to confirm). "
                 "Doors, windows, areas and checks (overlaps, setbacks, access, stairs, wet areas, light, the brief, "
                 "coverage, FAR, height) are worked out. Structure is not designed."),
    profile_parts=lambda p: [], profile_check=_profile_minimums,
))
