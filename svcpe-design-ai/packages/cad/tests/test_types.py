"""Engineered design types: inputs and their sources, calculations, guardrails, profiles, calculation sheet."""
import math

import pytest

from cad import guard
from cad.calc import hydraulics as hy
from cad.calc.sheet import render_pdf
from cad.types import Infeasible, NotReady, TYPES, run_design, status


def eng(**kw):
    return {k: {"value": v, "source": "engineer", "basis": "test"} for k, v in kw.items()}


BASE = [{"name": "RCC M25 base slab", "material": "concrete", "thickness_mm": 150},
        {"name": "PCC M10", "material": "lean_concrete", "thickness_mm": 100}]

DRAIN = eng(design_basis="uniform_slope", length_m=250, catchment_area_ha=2.0, runoff_coefficient=0.65, rainfall_intensity_mm_hr=80, slope_one_in=500,
            manning_n=0.015, freeboard_mm=150, available_width_m=1.5, top_above_gl_mm=0, wall_system="rcc",
            wall_spec="RCC M25", wall_thickness_mm=150, base_layers=BASE, rebar_bar="Y10", rebar_spacing_mm=200,
            rebar_cover_mm=40, cover="crossings", crossings=3, crossing_length_m=6, cover_load="vehicular",
            cover_slab_spec="RCC M30", cover_slab_thickness_mm=200, cover_slab_steel_kg_cum=120)

ROAD = eng(design_basis="typical_section", length_m=250, road_type="cc", work_type="new", width_m=5.5, camber_pct=2.5, top_above_gl_mm=150,
           layers=[{"name": "M30 PCC pavement", "material": "concrete", "thickness_mm": 150},
                   {"name": "PCC M10", "material": "lean_concrete", "thickness_mm": 75},
                   {"name": "WBM", "material": "granular", "thickness_mm": 150}],
           cutoff_walls=False, joint_spacing_m=2.0, longitudinal_joints=1)


# ---- hydraulics ----------------------------------------------------------------------------------------------------

def test_rational_and_manning():
    assert hy.rational_q(0.65, 80, 2.0) == pytest.approx(0.28889, rel=1e-4)
    a, p, r, v, q = hy.rect_flow(0.6, 0.5, 0.002, 0.015)
    assert (a, p) == pytest.approx((0.3, 1.6))
    assert v == pytest.approx((1 / 0.015) * (0.3 / 1.6) ** (2 / 3) * math.sqrt(0.002))
    y = hy.normal_depth_rect(q, 0.6, 0.002, 0.015)
    assert y == pytest.approx(0.5, abs=1e-6)


def test_sizing_picks_the_smallest_section_that_carries_the_flow():
    q, s, n, fb, step = 0.28889, 0.002, 0.015, 0.15, 0.05
    best = hy.size_rect(q, s, n, fb, 0.3, 1.2, None, step)
    assert best.q_cap >= q
    for k in range(6, 25):           # brute force every width
        b = k * step
        r = hy.check_rect(q, b, s, n, fb, None, step)
        assert b * r.wall_h >= best.b * best.wall_h - 1e-9


# ---- inputs and sources ----------------------------------------------------------------------------------------------

def test_missing_and_unconfirmed_inputs_block_the_design():
    v = dict(DRAIN)
    del v["slope_one_in"]
    v["runoff_coefficient"] = {"value": 0.65, "source": "suggested", "basis": "dense residential", "confirmed": False}
    st = status("drain", v)
    assert "slope_one_in" in st.missing and "runoff_coefficient" in st.unconfirmed and not st.ready
    with pytest.raises(NotReady):
        run_design("drain", v)


def test_conditional_inputs_and_defaults():
    v = dict(DRAIN) | eng(wall_system="pcc", cover="none")
    for k in ("rebar_bar", "rebar_spacing_mm", "rebar_cover_mm", "crossings", "crossing_length_m", "cover_load",
              "cover_slab_spec", "cover_slab_thickness_mm", "cover_slab_steel_kg_cum"):
        v.pop(k)
    st = status("drain", v)
    assert st.ready, (st.missing, st.unconfirmed)
    assert st.values["min_velocity_m_s"] == 0.6 and st.sources["min_velocity_m_s"].source == "default"


# ---- drain -----------------------------------------------------------------------------------------------------------

def test_drain_is_sized_from_the_flow():
    r = run_design("drain", DRAIN)
    q = r.results["q_design"]
    assert q == pytest.approx(0.28889, rel=1e-4)
    assert r.results["capacity"] >= q
    assert r.params["clear_width_mm"] == round(r.results["clear_width_m"] * 1000)
    assert r.params["cover_slab"]["covered_length_m"] == 18
    assert not r.stops
    assert any(f.id == "structural_not_calculated" and f.level == "note" for f in r.flags)
    assert [i.id for i in r.inputs][:3] == ["design_basis", "length_m", "catchment_area_ha"]
    assert len(r.steps) >= 5


def test_bigger_catchment_gives_a_bigger_drain():
    small = run_design("drain", DRAIN)
    big = run_design("drain", DRAIN | eng(catchment_area_ha=8.0))
    assert big.results["clear_width_m"] * big.results["wall_height_m"] > small.results["clear_width_m"] * small.results["wall_height_m"]


def test_drain_that_cannot_fit_is_infeasible():
    with pytest.raises(Infeasible) as e:
        run_design("drain", DRAIN | eng(available_width_m=0.55, max_depth_mm=400))
    assert e.value.steps and "Design flow" in e.value.steps[0].title


def test_engineer_fixed_size_too_small_is_a_stop():
    r = run_design("drain", DRAIN | eng(fixed_clear_width_mm=300, fixed_wall_height_mm=300))
    assert any(f.id == "capacity" and f.level == "stop" for f in r.flags)


def test_vehicular_cover_must_be_reinforced():
    r = run_design("drain", DRAIN | eng(cover_slab_steel_kg_cum=0))
    assert any(f.id == "vehicular_cover_unreinforced" and f.level == "stop" for f in r.flags)


# ---- road ------------------------------------------------------------------------------------------------------------

def test_cc_road_runs_and_notes_pavement_scope():
    r = run_design("road", ROAD)
    assert not r.stops
    assert r.params["joint_spacing_m"] == 2.0
    assert any(f.id == "pavement_not_designed" for f in r.flags)


def test_cc_road_with_granular_top_is_a_stop():
    bad = ROAD | eng(layers=[{"name": "WBM", "material": "granular", "thickness_mm": 150}])
    r = run_design("road", bad)
    assert any(f.id == "cc_surface" and f.level == "stop" for f in r.flags)


def test_thin_cc_slab_is_a_stop():
    bad = ROAD | eng(layers=[{"name": "CC 1:2:4", "material": "concrete", "thickness_mm": 60}])
    assert any(f.id == "cc_buildable" for f in run_design("road", bad).stops)


# ---- road with drain --------------------------------------------------------------------------------------------------

def _combined(**extra):
    v = eng(design_basis="typical_section", length_m=250, sides="both", gap_m=0, road_runoff_coefficient=0.85)
    for k, x in ROAD.items():
        if k != "length_m":
            v["road_" + k] = x
    for k, x in DRAIN.items():
        if k != "length_m":
            v["drain_" + k] = x
    return v | eng(**extra)


def test_road_runoff_is_added_to_the_drain_flow():
    alone = run_design("drain", DRAIN).results["q_design"]
    both = run_design("road_with_drain", _combined())
    road_q = 0.85 * 80 * (5.5 * 250 / 10000 / 2) / 360
    assert both.results["drain"]["q_design"] == pytest.approx(alone + road_q, rel=1e-6)
    assert any(f.id == "drain.structural_not_calculated" for f in both.flags)


def test_prefixed_conditions_work():
    v = _combined(drain_cover="none")
    st = status("road_with_drain", v)
    assert "drain_crossings" not in st.active and st.ready


# ---- profiles and sheet --------------------------------------------------------------------------------------------

def test_profiles_are_off_by_default_and_warn_when_on():
    v = DRAIN | eng(freeboard_mm=100)
    assert not any(f.layer == "profile" for f in run_design("drain", v).flags)
    on = run_design("drain", v, profiles=["svcpe-practice"])
    f = next(f for f in on.flags if f.id == "svcpe-practice.freeboard_150")
    assert f.level == "warning" and f.profile == "svcpe-practice"


def test_every_type_documents_its_checks():
    for t in TYPES.values():
        assert guard.universal_doc(t.id), t.id
        assert t.spec_text()


def test_calculation_sheet_pdf():
    r = run_design("drain", DRAIN)
    pdf = render_pdf(title="Test drain", type_title="Storm-water drain", version=1, status="APPROVED",
                     engine_version=r.engine_version, date="19/12/2026",
                     inputs=[i.model_dump() for i in r.inputs], steps=[s.model_dump() for s in r.steps],
                     results=r.table, flags=[f.model_dump() for f in r.flags], reasons={},
                     quantities=[q.model_dump() for q in r.quantities])
    assert pdf[:4] == b"%PDF" and len(pdf) > 3000
