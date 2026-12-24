"""Roads from levels and pavement traffic, road with drains on shared levels, floor plans, drafted drawings."""
import math

import pytest

import cad
from cad import guard
from cad.calc import pavement as PV
from cad.calc import plan as PL
from cad.inputs import InputError, validate_value
from cad.types import Infeasible, get_type, run_design


def make(type_id):
    spec = {i.id: i for i in get_type(type_id).inputs}

    def eng(**kw):
        return {k: {"value": validate_value(spec[k], v), "source": "engineer", "basis": "test"} for k, v in kw.items()}
    return eng


ROAD = make("road")
RWD = make("road_with_drain")
FP = make("floor_plan")
CC = [{"name": "M30 PCC pavement", "material": "concrete", "thickness_mm": 150}]


def levels(pairs):
    return [{"chainage_m": c, "ground_level_m": g} for c, g in pairs]


def road(lv, **kw):
    v = dict(design_basis="levels", survey_levels=lv, existing_surface="existing_road", min_raise_mm=100,
             max_gradient_one_in=30, road_type="cc", work_type="overlay", width_m=4.0, camber_pct=2.0, layers=CC,
             cutoff_walls=False, joint_spacing_m=2.0, longitudinal_joints=0)
    v.update(kw)
    return run_design("road", ROAD(**v))


# ---- roads from levels -----------------------------------------------------------------------------------------------

def test_road_levels_min_raise_and_gradient():
    lv = levels([(0, 100.0), (20, 100.0), (40, 99.0), (60, 100.0), (80, 100.0)])   # a 1 m dip
    r = road(lv)
    assert r.template_id == "road_profile"
    prof = r.params["profile"]
    for q in prof:
        assert q["finished_level_m"] >= q["existing_level_m"] + 0.1 - 1e-9
    for a, b in zip(prof, prof[1:]):
        g = abs(b["finished_level_m"] - a["finished_level_m"]) / (b["chainage_m"] - a["chainage_m"])
        assert g <= 1 / 30 + 1e-6
    # the dip is filled to the gradient limit, no lower: 100.1 - 20/30 = 99.433 (rounded up to the mm)
    assert prof[2]["finished_level_m"] == pytest.approx(99.434, abs=0.0015)
    rows = {q.item: q for q in r.quantities}
    assert "Profile correction course" in rows        # raise beyond the new layers in the dip
    assert not [f for f in r.flags if f.level == "stop"]


def test_road_cap_stops_and_names_the_property():
    lv = levels([(0, 100.0), (50, 100.2), (100, 100.4)])
    r = road(lv, max_levels=[{"chainage_m": 50, "level_m": 100.25, "label": "plinth H/o Rao"}])
    stop = next(f for f in r.flags if f.id == "above_max_level")
    assert stop.level == "stop" and "H/o Rao" in stop.message and "Ch 50" in stop.message


def test_road_cap_between_survey_points_adds_a_station():
    lv = levels([(0, 100.0), (100, 100.4)])
    r = road(lv, max_levels=[{"chainage_m": 30, "level_m": 101.0, "label": "gate"}])
    chs = [q["chainage_m"] for q in r.params["profile"]]
    assert 30 in chs and not r.params["profile"][1]["surveyed"]


def test_ground_road_box_cutting_and_fill():
    lv = levels([(0, 100.0), (30, 100.0), (60, 100.0)])
    layers = [{"name": "BC", "material": "bituminous", "thickness_mm": 40},
              {"name": "WMM", "material": "granular", "thickness_mm": 250}]
    r = road(lv, existing_surface="ground", min_raise_mm=150, road_type="bt", work_type="new", layers=layers, width_m=7)
    cut = next(q for q in r.quantities if q.item.startswith("Earthwork excavation"))
    assert cut.qty == pytest.approx(60 * 7 * (0.29 - 0.15), rel=1e-3)


def test_typical_section_still_works():
    r = run_design("road", ROAD(design_basis="typical_section", length_m=200, road_type="cc", work_type="new", width_m=4,
                                camber_pct=2, top_above_gl_mm=150, layers=CC, cutoff_walls=False, joint_spacing_m=2,
                                longitudinal_joints=0))
    assert r.template_id == "road_section"


def test_pavement_traffic_numbers():
    # 365 x A x [(1+r)^n - 1] / r with A = 800 x 1.05
    n = PV.cumulative_vehicles(800, 0.05, 15, 1)
    assert n == pytest.approx(365 * 840 * (1.05 ** 15 - 1) / 0.05, rel=1e-9)
    assert PV.design_msa(800, 0.05, 15, 2.5, 0.75, 1) == pytest.approx(n * 2.5 * 0.75 / 1e6, rel=1e-9)
    assert PV.subgrade_modulus_mpa(4) == 40 and PV.subgrade_modulus_mpa(10) == pytest.approx(17.6 * 10 ** 0.64)


def test_pavement_catalogue_from_a_profile(monkeypatch):
    prof = {"title": "t", "rules": {}, "pavement_catalogue": [
        {"road_type": "cc", "traffic_max": 5, "cbr_min": 4, "min_total_mm": 300, "min_surface_mm": 200, "source": "IRC test"}]}
    monkeypatch.setattr(guard, "profiles", lambda: {"test": prof})
    lv = levels([(0, 100.0), (50, 100.1)])
    r = run_design("road", ROAD(design_basis="levels", survey_levels=lv, existing_surface="existing_road", min_raise_mm=100,
                                max_gradient_one_in=30, road_type="cc", work_type="overlay", width_m=4, camber_pct=2,
                                layers=CC, cutoff_walls=False, joint_spacing_m=2, longitudinal_joints=0, traffic_cvpd=100,
                                traffic_growth_pct=5, design_life_yr=20, years_to_opening=1, subgrade_cbr_pct=6),
                   profiles=["test"])
    ids = {f.id for f in r.flags}
    assert {"test.catalogue_total", "test.catalogue_surface"} <= ids
    assert "pavement_not_designed" not in ids


# ---- road with drains on shared levels ------------------------------------------------------------------------------

def rwd(**kw):
    lv = [{"chainage_m": c, "ground_level_m": round(100 - c / 250, 3)} for c in range(0, 301, 30)]
    v = dict(design_basis="levels", sides="both", gap_m=0.3, road_runoff_coefficient=0.85, drain_top_above_road_edge_mm=0,
             road_survey_levels=lv, road_existing_surface="existing_road", road_min_raise_mm=100,
             road_max_gradient_one_in=30, road_road_type="cc", road_work_type="overlay", road_width_m=5.5,
             road_camber_pct=2.5, road_layers=CC, road_cutoff_walls=False, road_joint_spacing_m=2.0,
             road_longitudinal_joints=1, drain_flow_direction="increasing_chainage", drain_min_bed_slope_one_in=500,
             drain_catchment_area_ha=1.5, drain_catchment_spread="along_length", drain_runoff_coefficient=0.6,
             drain_rainfall_intensity_mm_hr=80, drain_manning_n=0.015, drain_freeboard_mm=150,
             drain_available_width_m=1.2, drain_wall_system="pcc", drain_wall_spec="PCC M15", drain_wall_thickness_mm=300,
             drain_base_layers=[{"name": "PCC M15 base", "material": "lean_concrete", "thickness_mm": 150}],
             drain_cover="none", drain_outfall_bed_level_m=97.6)
    v.update(kw)
    return run_design("road_with_drain", RWD(**v))


def test_drain_wall_tops_follow_the_road_edge():
    r = rwd()
    assert r.template_id == "road_drain_profile"
    road, drain = r.params["road"]["profile"], r.params["drain"]["profile"]
    for q, d in zip(road, drain):
        assert d["ground_level_m"] == pytest.approx(q["finished_level_m"] - 0.025 * 2.75, abs=0.0011)
    assert any(s.title.startswith("Drain: catchment (road and external)") for s in r.steps)
    assert cad.sheet_titles(r.template_id, r.params) == ["ROAD LONGITUDINAL SECTION", "DRAIN LONGITUDINAL SECTION",
                                                         "TYPICAL CROSS SECTION", "CROSS SECTIONS"]


def test_kerbs_and_inlets():
    r = rwd(kerb=True, kerb_spec="Precast CC M25 kerb", kerb_width_mm=150, kerb_height_mm=150, kerb_depth_mm=300,
            inlet_capacity_lps=0.2, max_inlet_spacing_m=10)
    q = {x.item: x for x in r.quantities}
    assert q["Precast CC M25 kerb"].qty == pytest.approx(600)
    per_m = 0.85 * 80 * (2.75 / 10000) / 360 * 1000
    spacing = math.floor(0.2 / per_m * 2) / 2
    assert r.results["inlet_spacing"] == spacing
    assert q["Inlets from road into drain"].qty == 2 * (int(300 // spacing) + 1)


# ---- floor plans ----------------------------------------------------------------------------------------------------

def R(n, k, f, x, y, w, d, to=""):
    return dict(name=n, kind=k, floor=f, x_m=x, y_m=y, w_m=w, d_m=d, door_to=to)


GROUND = [R("Parking", "parking", 0, 0.75, 1.65, 3.0, 4.2), R("Hall", "living", 0, 3.75, 1.65, 4.65, 4.2),
          R("Stair", "stair", 0, 0.75, 5.85, 3.0, 3.0, "Passage"), R("Passage", "passage", 0, 3.75, 5.85, 1.5, 8.25),
          R("Kitchen", "kitchen", 0, 5.25, 5.85, 3.15, 3.0), R("Bedroom 1", "bedroom", 0, 0.75, 8.85, 3.0, 3.6),
          R("Bedroom 2", "bedroom", 0, 5.25, 8.85, 3.15, 3.6), R("Toilet 1", "toilet", 0, 0.75, 12.45, 1.8, 1.65, "Bedroom 1"),
          R("Utility", "utility", 0, 2.55, 12.45, 1.2, 1.65), R("Toilet 2", "toilet", 0, 5.25, 12.45, 1.5, 1.65),
          R("Store", "store", 0, 6.75, 12.45, 1.65, 1.65)]


def plan(rooms, floors=1, **kw):
    v = dict(building_use="Residential building", plot_width_m=9.14, plot_depth_m=15.24, setback_front_m=1.5,
             setback_rear_m=1.0, setback_left_m=0.6, setback_right_m=0.6, floors=floors, floor_height_m=3.0,
             wall_ext_mm=230, wall_int_mm=115, window_floor_ratio=0.1, rooms=rooms)
    v.update(kw)
    return run_design("floor_plan", FP(**v))


def stops(r):
    return {f.id: f.message for f in r.flags if f.level == "stop"}


def test_house_plan_works_and_every_room_is_reached():
    r = plan(GROUND)
    assert not stops(r)
    ops = r.params["openings"]
    assert sum(o["kind"] == "main_door" for o in ops) == 1
    assert any(o["room"] == "Parking" and o["to"] == "outside" and o["kind"] == "opening" for o in ops)
    for name in ("Bedroom 1", "Bedroom 2", "Kitchen", "Hall"):
        assert any(o["room"] == name and o["kind"] == "window" for o in ops), name
    assert any(o["room"] == "Toilet 2" and o["kind"] == "ventilator" for o in ops)
    a = r.results
    assert a["coverage_pct"] == pytest.approx(a["total_sqm"] / (9.14 * 15.24) * 100)
    assert cad.sheet_titles(r.template_id, r.params) == ["SITE PLAN", "GROUND FLOOR PLAN"]


def test_clear_sizes_deduct_half_walls():
    r = plan(GROUND)
    bed = next(x for x in r.results["rooms"] if x["name"] == "Bedroom 1")
    # left wall outside (230), right and front/rear inside (115)
    assert bed["clear_w"] == pytest.approx(3.0 - 0.115 - 0.0575)
    assert bed["clear_d"] == pytest.approx(3.6 - 0.0575 - 0.0575)


def test_overlap_setback_and_access_stops():
    rooms = [dict(x) for x in GROUND]
    rooms[6] = R("Bedroom 2", "bedroom", 0, 5.25, 8.85, 3.6, 3.6)        # past the right setback
    rooms.append(R("Pooja", "pooja", 0, 1.0, 9.0, 1.0, 1.0))              # inside Bedroom 1
    s = stops(plan(rooms))
    assert "beyond_setbacks" in s and "rooms_overlap" in s


def test_room_with_no_way_in_is_a_stop():
    rooms = [x for x in GROUND if x["name"] != "Passage"]
    s = stops(plan(rooms))
    assert "no_access" in s or "doors" in s


def test_snapping_joins_close_edges():
    rooms = [dict(x) for x in GROUND]
    rooms[1] = R("Hall", "living", 0, 3.82, 1.65, 4.58, 4.2)               # 70 mm gap to the parking
    r = plan(rooms)
    hall = next(x for x in r.params["rooms"] if x["name"] == "Hall")
    assert hall["x"] == pytest.approx(3.75)
    assert "Hall" in r.steps[1].result


def test_upper_floor_stairs_and_wet_areas():
    up = [R("Family", "living", 1, 3.75, 1.65, 4.65, 4.2), R("Bedroom 3", "bedroom", 1, 0.75, 1.65, 3.0, 4.2),
          R("Stair 1", "stair", 1, 0.75, 5.85, 3.0, 3.0, "Lobby"), R("Lobby", "lobby", 1, 3.75, 5.85, 1.5, 8.25),
          R("Toilet 3", "toilet", 1, 5.25, 5.85, 1.5, 1.5)]                # above the kitchen (wet): stacked
    r = plan(GROUND + up, floors=2)
    assert "stairs" not in stops(r)
    moved = [dict(x) for x in up]
    moved[2] = R("Stair 1", "stair", 1, 5.25, 8.85, 3.0, 3.0, "Lobby")
    moved.append(R("Toilet 4", "toilet", 1, 0.75, 8.85, 1.5, 1.5, "Bedroom 3"))
    r2 = plan(GROUND + moved, floors=2)
    assert "stairs" in stops(r2)
    assert any("Toilet 4" in w for w in r2.results["wet"])
    assert not any("Toilet 3" in w for w in r2.results["wet"])        # above the kitchen


def test_bye_law_limits_and_brief():
    r = plan(GROUND, max_coverage_pct=50, max_far=0.5,
             programme=[{"name": "Bedroom 1", "min_area_sqm": 12}, {"name": "Pooja"}],
             room_minimums=[{"kind": "bedroom", "min_width_m": 3.0}])
    s = stops(r)
    assert "coverage" in s and "far" in s
    ids = {f.id for f in r.flags}
    assert {"brief_missing", "brief_sizes", "room_minimums"} <= ids


def test_floors_and_names_are_validated():
    with pytest.raises(Infeasible):
        plan(GROUND + [R("Hall", "living", 0, 3.75, 1.65, 1.0, 1.0)])
    with pytest.raises(Infeasible):
        plan(GROUND, floors=2)                                              # no rooms on the first floor
    with pytest.raises(InputError):
        validate_value({i.id: i for i in get_type("floor_plan").inputs}["rooms"], [R("X", "garage", 0, 1, 1, 2, 2)])


def test_plan_geometry_helpers():
    a, b = PL.Room("A", "bedroom", 0, 0, 0, 3, 3), PL.Room("B", "passage", 0, 3, 1, 1.2, 4)
    assert PL.shared(a, b).length == pytest.approx(2.0)
    assert PL.shared(a, PL.Room("C", "toilet", 0, 3, 3, 1, 1)) is None     # corner only
    assert PL.overlaps([a, PL.Room("D", "store", 0, 2, 2, 2, 2)])


# ---- drafted drawings ----------------------------------------------------------------------------------------------

DRAWING = {"title": "COMPOUND WALL", "heading": "Typical section", "entities": [
    {"type": "rect", "x1": -0.3, "y1": -0.75, "x2": 0.3, "y2": 0.0, "material": "masonry"},
    {"type": "rect", "x1": -0.115, "y1": 0.0, "x2": 0.115, "y2": 1.8, "material": "masonry"},
    {"type": "dim", "a": [0.115, 0], "b": [0.115, 1.8], "direction": "vertical", "offset": 0.4},
    {"type": "text", "at": [0, -1.0], "text": "PCC 1:4:8"}]}


def drafted(dr):
    spec = {i.id: i for i in get_type("drafted").inputs}
    return run_design("drafted", {"description": {"value": "wall", "source": "drafted"},
                                  "drawing": {"value": validate_value(spec["drawing"], dr), "source": "drafted"}})


def test_drafted_drawing_is_stamped_and_has_no_quantities():
    r = drafted(DRAWING)
    assert r.level == "drafted" and r.quantities == []
    assert any(f.id == "not_engineered" and f.level == "warning" for f in r.flags)
    out = cad.render_set(r.template_id, r.params, cad.Meta(), ("dxf",))
    assert b"NOT ENGINEERED" in out["sheets"][0]["dxf"]


@pytest.mark.parametrize("bad", [
    {"type": "line", "a": [0, 0], "b": [0, 0]},
    {"type": "rect", "x1": 0, "y1": 0, "x2": 0, "y2": 1},
    {"type": "circle", "c": [0, float("nan")], "r": 1},
    {"type": "polyline", "points": [[0, 0], [1, 0]], "closed": True},
    {"type": "dim", "a": [0, 0], "b": [0, 1], "direction": "horizontal", "offset": 1},
    {"type": "blob"},
])
def test_drafted_bad_geometry_is_rejected(bad):
    spec = {i.id: i for i in get_type("drafted").inputs}
    with pytest.raises(InputError):
        validate_value(spec["drawing"], {**DRAWING, "entities": [bad]})


def test_drafted_text_only_is_a_template_error():
    r = drafted({**DRAWING, "entities": [{"type": "text", "at": [0, 0], "text": "hello"}]})
    assert any(f.level == "stop" for f in r.flags)


# ---- every new set renders --------------------------------------------------------------------------------------------

def test_new_sets_render_dxf_svg_pdf():
    for r in (road(levels([(0, 100.0), (40, 100.3), (80, 100.1)])), rwd(), plan(GROUND), drafted(DRAWING)):
        out = cad.render_set(r.template_id, r.params, cad.Meta(project="t"), ("dxf", "svg", "pdf"))
        assert out["pdf"][:4] == b"%PDF"
        for sh in out["sheets"]:
            assert sh["dxf"] and sh["svg"].lstrip().startswith(b"<")
