"""CAD engine tests. The SVCPE cases must reproduce SVCPE's own estimate quantities."""
import json
from pathlib import Path

import ezdxf
import pytest
from pydantic import ValidationError

import cad

CASES = json.loads((Path(__file__).parents[3] / "eval" / "cases" / "svcpe.json").read_text())


@pytest.mark.parametrize("case", CASES, ids=[c["id"] for c in CASES])
def test_quantities_match_svcpe_estimate(case):
    ev = cad.evaluate(case["template"], case["params"])
    got = {r.item: r.qty for r in ev.quantities}
    for item, want in case["expected"].items():
        assert item in got, f"missing {item}"
        assert got[item] == pytest.approx(want, rel=1e-3, abs=0.011), item


@pytest.mark.parametrize("case", CASES, ids=[c["id"] for c in CASES])
def test_svcpe_designs_pass_rules(case):
    ev = cad.evaluate(case["template"], case["params"])
    assert ev.ok, ev.checks


@pytest.mark.parametrize("case", CASES, ids=[c["id"] for c in CASES])
def test_dxf_is_valid(case, tmp_path):
    files = cad.render(case["template"], case["params"], formats=("dxf",))
    p = tmp_path / "x.dxf"
    p.write_bytes(files["dxf"])
    doc = ezdxf.readfile(p)
    auditor = doc.audit()
    assert not auditor.has_errors
    assert len(doc.modelspace()) > 20


def test_bad_params_are_rejected():
    with pytest.raises(ValidationError):
        cad.evaluate("road_section", {"width_m": -1, "layers": []})


def test_cutoff_geometry_check():
    ev = cad.evaluate("road_section", {"width_m": 3.0, "layers": [
        {"name": "CC 1:2:4", "material": "concrete", "thickness_mm": 100},
        {"name": "Sand", "material": "sand", "thickness_mm": 300, "between_cutoffs": True}],
        "cutoff": {"width_mm": 225, "depth_mm": 200}})
    assert any(c.param == "cutoff.depth_mm" for c in ev.checks)


def test_road_with_drain_doubles_drain_quantities():
    road = CASES[0]["params"]
    drain = CASES[4]["params"] | {"cover_slab": None}
    one = cad.evaluate("road_with_drain", {"road": road, "drain": drain, "sides": "left"})
    two = cad.evaluate("road_with_drain", {"road": road, "drain": drain, "sides": "both"})
    w1 = next(r.qty for r in one.quantities if r.item == "Drain: PCC M15 side walls")
    w2 = next(r.qty for r in two.quantities if r.item == "Drain: PCC M15 side walls")
    assert w2 == pytest.approx(2 * w1)
    assert cad.render("road_with_drain", {"road": road, "drain": drain, "sides": "both"}, formats=("dxf",))["dxf"]


def test_catalog_has_schemas():
    cat = cad.template_catalog()
    assert {c["id"] for c in cat} == {"road_section", "rect_drain", "road_with_drain", "drain_reaches", "road_profile",
                                      "road_drain_profile", "floor_plan", "drafted"}
    assert all("properties" in c["schema"] for c in cat)


ODISHA = json.loads((Path(__file__).parents[3] / "eval" / "cases" / "odisha.json").read_text())


@pytest.mark.parametrize("case", ODISHA, ids=[c["id"][:2] for c in ODISHA])
def test_every_odisha_golden_project_fits_a_template(case):
    ev = cad.evaluate(case["template"], case["params"])
    assert ev.ok, ev.checks
    assert cad.render(case["template"], case["params"], formats=("dxf",))["dxf"]


def test_drain_rebar_drawing_stays_small(tmp_path):
    """Rebar dots are drawn per bar in the cross-section only (regression: mm/m mix-up drew ~24,000 of them)."""
    road = CASES[0]["params"]
    drain = CASES[4]["params"] | {"rebar": {"bar": "Y10", "spacing_mm": 200, "cover_mm": 40}}
    dxf = cad.render("road_with_drain", {"road": road, "drain": drain, "sides": "both"}, formats=("dxf",))["dxf"]
    p = tmp_path / "x.dxf"
    p.write_bytes(dxf)
    rebar = [e for e in ezdxf.readfile(p).modelspace() if e.dxf.layer == "S-REBAR" and e.dxftype() == "CIRCLE"]
    assert 0 < len(rebar) < 200
    assert len(dxf) < 1_000_000
