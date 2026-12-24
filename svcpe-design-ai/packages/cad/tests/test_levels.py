"""Drain designed from survey levels: survey reading, flow build-up, reaches, bed levels, outfall, drawing set."""
import io

import pytest

import cad
from cad.calc import hydraulics as hy
from cad.calc import profile as P
from cad.inputs import validate_value, value_text
from cad.survey import ParseError, file_text, parse_chainage, parse_table
from cad.types import Infeasible, get_type, run_design

SPEC = {i.id: i for i in get_type("drain").inputs}
LEVEL_COLS = [{"id": "chainage_m", "kind": "chainage"}, {"id": "ground_level_m"},
              {"id": "remark", "kind": "text", "required": False}]
BASE = [{"name": "PCC M15 base", "material": "lean_concrete", "thickness_mm": 150}]


def eng(**kw):
    return {k: {"value": validate_value(SPEC[k], v), "source": "engineer", "basis": "test"} for k, v in kw.items()}


def drain(levels, **kw):
    """A levels-based drain with plain defaults; kw overrides inputs."""
    v = dict(design_basis="levels", survey_levels=levels, flow_direction="increasing_chainage", min_bed_slope_one_in=500,
             catchment_area_ha=1.0, catchment_spread="at_head", runoff_coefficient=0.6, rainfall_intensity_mm_hr=80,
             manning_n=0.015, freeboard_mm=150, available_width_m=1.5, top_above_gl_mm=0, wall_system="pcc",
             wall_spec="PCC M15", wall_thickness_mm=300, base_layers=BASE, cover="none", outfall_bed_level_m=90.0)
    v.update(kw)
    return eng(**v)


def falling(length=100, step=20, top=100.0, fall_per_m=1 / 200):
    return [{"chainage_m": c, "ground_level_m": round(top - c * fall_per_m, 3)} for c in range(0, length + 1, step)]


def profile_of(r):
    return r.params["profile"]


# ---- survey reading --------------------------------------------------------------------------------------------------

def test_chainage_notations():
    assert parse_chainage("0+020") == 20 and parse_chainage("1+250.5") == 1250.5
    assert parse_chainage("0/020") == 20 and parse_chainage("20 m") == 20 and parse_chainage(35) == 35
    with pytest.raises(ParseError):
        parse_chainage("abc")


def test_pasted_sheet_with_title_header_and_total():
    text = "LEVELS - WARD 12\nCh.\tR.L.\tRemarks\n0+000\t100.50\tH/o Rao\n0+030\t100.42\n0+060\t100.31\tnallah\nTotal\t\t"
    rows, _ = parse_table(text, LEVEL_COLS)
    assert [r["chainage_m"] for r in rows] == [0, 30, 60]
    assert rows[0]["ground_level_m"] == 100.5 and rows[0]["remark"] == "H/o Rao"


def test_excel_with_offsets_needs_the_drain_line():
    import openpyxl
    wb = openpyxl.Workbook()
    wb.active.append(["notes only"])
    ws = wb.create_sheet("Levels")
    ws.append(["Chainage", "Offset", "R.L."])
    for c, g in ((0, 100.0), (30, 99.9)):
        ws.append([f"0+{c:03d}", 0, g])
        ws.append([f"0+{c:03d}", 3.5, g + 0.2])
    buf = io.BytesIO()
    wb.save(buf)
    text = file_text("levels.xlsx", buf.getvalue())       # picks the sheet with the numbers
    with pytest.raises(ParseError, match="several offsets"):
        parse_table(text, LEVEL_COLS)
    rows, note = parse_table(text, LEVEL_COLS, offset_m=0)
    assert [(r["chainage_m"], r["ground_level_m"]) for r in rows] == [(0, 100.0), (30, 99.9)] and "offset 0" in note
    with pytest.raises(ParseError, match="xlsx"):
        file_text("old.xls", b"")


def test_table_values_read_as_text():
    rows = validate_value(SPEC["point_inflows"], [{"chainage_m": "0+080", "area_ha": 0.4, "label": "lane 3"}])
    assert value_text(SPEC["point_inflows"], rows) == "0.4 ha at Ch 80 (lane 3)"
    lv = validate_value(SPEC["survey_levels"], falling())
    assert value_text(SPEC["survey_levels"], lv).startswith("6 levels, Ch 0 to 100")


# ---- flow build-up -----------------------------------------------------------------------------------------------------

def test_flow_builds_up_along_the_drain():
    f = P.Flow(c=0.6, i=80, total_ha=3.0, spread="along_length", inflows=[(50, 1.0)], length=100)
    assert f.area_before(0) == 0
    assert f.area_before(50) == pytest.approx(1.0)            # half of the 2 ha spread; the side drain joins below
    assert f.area_before(50.001) == pytest.approx(2.0, abs=1e-4)
    assert f.area_before(100) == pytest.approx(3.0)
    assert f.q_after(50) == pytest.approx(hy.rational_q(0.6, 80, 2.0))
    at_head = P.Flow(c=0.6, i=80, total_ha=3.0, spread="at_head", inflows=[], length=100)
    assert at_head.area_before(1) == at_head.area_before(100) == 3.0


# ---- one reach, hand checks ----------------------------------------------------------------------------------------------

def test_constant_flow_on_falling_ground_follows_the_ground():
    r = run_design("drain", drain(falling()))
    assert r.template_id == "drain_reaches" and not r.stops
    (reach,) = r.results["reaches"]
    q = hy.rational_q(0.6, 80, 1.0)
    assert reach["q_design"] == pytest.approx(q)
    assert reach["slope_one_in"] == pytest.approx(200)        # ground 1 in 200 is steeper than the 1 in 500 minimum
    y = hy.normal_depth_rect(q, reach["clear_width_m"], 1 / 200, 0.015)
    need = max(y + 0.15, 0.3)
    hs = [p["top_level_m"] - p["bed_level_m"] for p in profile_of(r)]
    assert all(need - 1e-9 <= h <= need + 0.0015 for h in hs)   # constant wall height (bed rounded down to the mm)
    assert reach["capacity"] >= q


def test_flat_ground_puts_the_bed_at_the_flattest_gradient():
    flat = [{"chainage_m": c, "ground_level_m": 100.0} for c in range(0, 101, 25)]
    r = run_design("drain", drain(flat))
    (reach,) = r.results["reaches"]
    assert reach["slope_one_in"] == pytest.approx(500)
    beds = [p["bed_level_m"] for p in profile_of(r)]
    assert beds[0] - beds[-1] == pytest.approx(100 / 500, abs=0.0015)
    h = [100.0 - b for b in beds]
    assert h[-1] - h[0] == pytest.approx(0.2, abs=0.0015)      # the drain gets 0.2 m deeper over 100 m


def test_rising_ground_deepens_the_drain_and_no_bed_rises():
    rising = [{"chainage_m": c, "ground_level_m": 100 + c * 0.004} for c in range(0, 101, 20)]
    r = run_design("drain", drain(rising))
    beds = [p["bed_level_m"] for p in profile_of(r)]
    assert all(b2 <= b1 + 1e-9 for b1, b2 in zip(beds, beds[1:]))
    assert r.results["reaches"][0]["slope_one_in"] == pytest.approx(500)


# ---- several reaches ------------------------------------------------------------------------------------------------------

LONG = [{"chainage_m": c, "ground_level_m": g} for c, g in
        [(0, 509.86), (30, 509.70), (60, 509.48), (90, 509.30), (120, 509.10), (150, 508.95), (180, 508.78), (210, 508.66),
         (240, 508.64), (270, 508.60), (300, 508.58), (330, 508.55), (360, 508.47), (390, 508.41), (420, 508.20)]]


def long_drain(**kw):
    return drain(LONG, catchment_area_ha=4.5, catchment_spread="along_length", min_reach_length_m=60,
                 point_inflows=[{"chainage_m": 120, "area_ha": 0.8}, {"chainage_m": 270, "area_ha": 1.2}],
                 runoff_coefficient=0.6, rainfall_intensity_mm_hr=75, min_bed_slope_one_in=600, available_width_m=1.6,
                 wall_thickness_mm=150, outfall_bed_level_m=507.1, **kw)


def _check_reaches(r, length):
    rs = r.results["reaches"]
    assert rs[0]["from_ch"] == 0 and rs[-1]["to_ch"] == length
    assert all(a["to_ch"] == b["from_ch"] for a, b in zip(rs, rs[1:]))
    assert all(b["clear_width_m"] >= a["clear_width_m"] for a, b in zip(rs, rs[1:]))      # never narrower downstream
    assert all(x["capacity"] >= x["q_design"] * (1 - 1e-6) for x in rs)
    pts = profile_of(r)
    assert not any(f.id == "capacity" for f in r.flags)
    return rs, pts


def test_flow_and_reaches_along_a_long_drain():
    r = run_design("drain", long_drain())
    rs, pts = _check_reaches(r, 420)
    assert r.results["q_design"] == pytest.approx(hy.rational_q(0.6, 75, 4.5))
    assert len(rs) >= 2 and all(x["to_ch"] - x["from_ch"] >= 60 for x in rs)
    # every point carries its flow: wall less freeboard is at least the normal depth there (checked at the stations)
    f = P.Flow(c=0.6, i=75, total_ha=4.5, spread="along_length", inflows=[(120, 0.8), (270, 1.2)], length=420)
    for p in pts:
        reach = next(x for x in rs if x["from_ch"] <= p["chainage_m"] <= x["to_ch"])
        bed = p["bed_level_ds_m"] if p["bed_level_ds_m"] is not None else p["bed_level_m"]
        q = f.q_before(p["chainage_m"]) if p["chainage_m"] == reach["to_ch"] else f.q_after(p["chainage_m"])
        if q > 0:
            y = hy.normal_depth_rect(q, reach["clear_width_m"], 1 / reach["slope_one_in"], 0.015)
            assert p["top_level_m"] - bed >= y + 0.15 - 1e-9


def test_engineer_reach_breaks_and_a_drop_at_the_break():
    r = run_design("drain", long_drain(reach_breaks_m=[210]))
    rs, pts = _check_reaches(r, 420)
    assert [x["to_ch"] for x in rs] == [210, 420]
    brk = next(p for p in pts if p["chainage_m"] == 210)
    if brk["bed_level_ds_m"] is not None:                       # a drop: the bed goes down, never up
        assert brk["bed_level_ds_m"] < brk["bed_level_m"]


def test_decreasing_chainage_mirrors_the_design():
    up = run_design("drain", long_drain())
    mirrored = [{"chainage_m": 420 - x["chainage_m"], "ground_level_m": x["ground_level_m"]} for x in LONG]
    down = run_design("drain", drain(mirrored, flow_direction="decreasing_chainage", catchment_area_ha=4.5,
                                     catchment_spread="along_length", min_reach_length_m=60,
                                     point_inflows=[{"chainage_m": 300, "area_ha": 0.8}, {"chainage_m": 150, "area_ha": 1.2}],
                                     rainfall_intensity_mm_hr=75, min_bed_slope_one_in=600, available_width_m=1.6,
                                     wall_thickness_mm=150, outfall_bed_level_m=507.1))
    a = [(x["clear_width_m"], round(x["to_ch"] - x["from_ch"], 6)) for x in up.results["reaches"]]
    b = [(x["clear_width_m"], round(abs(x["to_ch"] - x["from_ch"]), 6)) for x in down.results["reaches"]]
    assert a == b
    assert up.results["bed_outfall"] == pytest.approx(down.results["bed_outfall"])


# ---- outfall ----------------------------------------------------------------------------------------------------------------

def test_outfall_checks():
    ok = run_design("drain", drain(falling()))
    assert ok.results["bed_outfall"] > 90 and not any(f.id.startswith("outfall") for f in ok.flags)
    high = run_design("drain", drain(falling(), outfall_bed_level_m=ok.results["bed_outfall"] + 0.1))
    assert next(f for f in high.flags if f.id == "outfall_gravity").level == "stop"
    v = drain(falling())
    del v["outfall_bed_level_m"]
    missing = run_design("drain", v)
    assert next(f for f in missing.flags if f.id == "outfall_level_missing").level == "warning"
    hfl = run_design("drain", drain(falling(), outfall_hfl_m=ok.results["bed_outfall"] + 0.2))
    assert next(f for f in hfl.flags if f.id == "outfall_submerged").level == "warning"


def test_wide_survey_gaps_are_noted():
    r = run_design("drain", drain(falling(length=120, step=60)))
    assert next(f for f in r.flags if f.id == "survey_spacing").level == "note"


@pytest.mark.parametrize("kw, msg", [
    (dict(point_inflows=[{"chainage_m": 150, "area_ha": 0.2}]), "outside the survey"),
    (dict(point_inflows=[{"chainage_m": 100, "area_ha": 0.2}]), "outfall end"),
    (dict(point_inflows=[{"chainage_m": 40, "area_ha": 2.0}]), "more than the total"),
    (dict(reach_breaks_m=[0]), "inside the drain"),
    (dict(available_width_m=0.7), "narrowest clear width"),
])
def test_impossible_inputs_are_explained(kw, msg):
    with pytest.raises(Infeasible, match=msg):
        run_design("drain", drain(falling(), **kw))


# ---- drawing set and quantities ----------------------------------------------------------------------------------------------

def test_reaches_give_a_drawing_set_and_quantities_per_reach():
    r = run_design("drain", long_drain(cover="crossings", crossing_chainages_m=[45, 365], crossing_length_m=8,
                                       cover_load="pedestrian", cover_slab_spec="RCC M25", cover_slab_thickness_mm=100,
                                       cover_slab_steel_kg_cum=80))
    out = cad.render_set(r.template_id, r.params, cad.Meta(project="Test"), ("dxf", "svg", "pdf"))
    assert [s["title"] for s in out["sheets"]] == ["LONGITUDINAL SECTION", "CROSS SECTIONS"]
    assert all(s["dxf"] and s["svg"] for s in out["sheets"]) and out["pdf"][:4] == b"%PDF"
    n = len(r.results["reaches"])
    walls = [q for q in r.quantities if q.item == "PCC M15 side walls"]
    assert len(walls) == n and all(q.note.startswith("Reach") for q in walls)
    slabs = [q for q in r.quantities if q.item == "RCC M25 cover slab"]
    assert sum(q.length_m for q in slabs) == pytest.approx(16)       # two crossings of 8 m
    table = next(s.table for s in r.steps if s.table)
    assert table[0][0] == "Chainage (m)" and len(table) == len(profile_of(r)) + 1
