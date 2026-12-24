"""Template fit check: can every golden project be expressed as a template, and how close do the
template quantities come to the project's own estimate?

    python eval/template_fit.py ../golden          # writes eval/cases/odisha.json and prints a table

SVCPE cases (eval/cases/svcpe.json) are matched item by item in the unit tests. Odisha estimates also
price approaches and extra filling, so for them the quantity ratio is reported for information only.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import cad

HERE = Path(__file__).parent
FT = 0.3048


def road_params(pv: dict, length_m: float) -> dict:
    cc124, cc136 = pv.get("cc124_mm", 100), pv.get("cc136_mm", 100)
    sand = pv.get("sand_mm") or pv.get("sand_inner_mm") or 100
    cut = None
    if "cutoff_w_mm" in pv or "cutoff_cc136_mm" in pv:
        w = pv.get("cutoff_w_mm") or pv.get("cutoff_cc136_mm")
        dpt = pv.get("cutoff_d_mm") or pv.get("cutoff_below_gl_mm") or w
        cut = {"width_mm": w, "depth_mm": max(dpt, sand), "name": "CC 1:3:6 cutoff wall",
               "bed_mm": pv.get("cutoff_sand_mm") or pv.get("sand_outer_mm") or 0, "bed_name": "Sand bed under cutoff"}
    layers = [{"name": "CC 1:2:4", "material": "concrete", "thickness_mm": cc124},
              {"name": "CC 1:3:6", "material": "lean_concrete", "thickness_mm": cc136},
              {"name": "Sand filling", "material": "sand", "thickness_mm": sand, "between_cutoffs": cut is not None}]
    p = {"road_type": "cc", "width_m": pv["width_m"], "layers": layers, "top_above_gl_mm": cc124 + cc136,
         "camber_pct": pv.get("camber_pct", 0), "cutoff": cut, "length_m": length_m}
    if pv.get("shoulder_earth_m") or pv.get("shoulder_earth_mm"):
        p["shoulder"] = {"width_m": pv.get("shoulder_earth_m", 0.3), "thickness_mm": pv.get("shoulder_earth_mm", 100), "name": "Earth filling"}
    return p


DRAINS = {  # from truth.params_verified, written out per project (drain layouts differ too much for a generic adapter)
    "11": {"clear_width_mm": 610, "wall_height_mm": 610, "wall_thickness_mm": 152, "wall_name": "RCC M20 walls", "wall_material": "concrete",
           "base_layers": [{"name": "RCC M20 base", "material": "concrete", "thickness_mm": 76},
                           {"name": "CC 1:3:6", "material": "lean_concrete", "thickness_mm": 102},
                           {"name": "Sand filling", "material": "sand", "thickness_mm": 102}]},
    "14": {"clear_width_mm": 800, "wall_height_mm": 700, "wall_thickness_mm": 150, "wall_name": "RCC M20 walls", "wall_material": "concrete",
           "base_layers": [{"name": "RCC M20 base slab", "material": "concrete", "thickness_mm": 150},
                           {"name": "Concrete blinding", "material": "lean_concrete", "thickness_mm": 50}],
           "rebar": {"bar": "Y10", "spacing_mm": 300}},
    "37": {"clear_width_mm": 600, "wall_height_mm": 600, "wall_thickness_mm": 300, "wall_name": "CC 1:3:6 walls",
           "coping": {"name": "CC 1:2:4 coping", "thickness_mm": 75},
           "base_layers": [{"name": "CC 1:3:6 base", "material": "lean_concrete", "thickness_mm": 100, "extra_width_m": 0.15},
                           {"name": "Sand filling", "material": "sand", "thickness_mm": 100, "extra_width_m": 0.15}]},
    "38": {"clear_width_mm": 550, "wall_height_mm": 600, "wall_thickness_mm": 250, "wall_name": "CC 1:3:6 walls",
           "bed_coat": {"name": "CC 1:2:4 wearing coat on bed", "thickness_mm": 50}, "plaster": {"name": "6 mm CM 1:4 plaster"},
           "base_layers": [{"name": "CC 1:3:6 base", "material": "lean_concrete", "thickness_mm": 100},
                           {"name": "Sand filling", "material": "sand", "thickness_mm": 100}]},
    "39": {"clear_width_mm": 610, "wall_height_mm": 610, "wall_thickness_mm": 305, "wall_name": "CC 1:3:6 walls",
           "bed_coat": {"name": "CC 1:2:4 wearing coat on bed", "thickness_mm": 50}, "plaster": {"name": "12 mm CM 1:6 plaster"},
           "base_layers": [{"name": "CC 1:3:6 base", "material": "lean_concrete", "thickness_mm": 152},
                           {"name": "Sand filling", "material": "sand", "thickness_mm": 152}]},
}


def est_length(items: list[dict]) -> float | None:
    for code in ("AR0307", "AR0303", "AR0115"):
        for it in items:
            if it["code"].startswith(code) and it["rows"]:
                feet = (it["total"] or [0, ""])[1] in ("Cft", "Sft")
                L = max(r["L"] for r in it["rows"])
                return round(L * FT, 2) if feet else L
    return None


def est_totals(items: list[dict]) -> dict[str, float]:
    out = {}
    for key, code in (("CC 1:2:4", "AR0307"), ("CC 1:3:6", "AR0303"), ("Sand", "AR0115")):
        t = [it["total"] for it in items if it["code"].startswith(code) and it["total"]]
        if t:
            q, u = t[0]
            out[key] = q * FT ** 3 if u == "Cft" else q
    return out


def main(golden: Path) -> None:
    cases, table = [], []
    for f in sorted((golden / "ppms_odisha").glob("*/golden.json")):
        g = json.loads(f.read_text())
        k, pv = g["id"][:2], g["truth"]["params_verified"]
        L = est_length(g["items"])
        if pv["structure"].startswith("cc_road"):
            tid, params = "road_section", road_params(pv, L or 100)
        else:
            tid, params = "rect_drain", dict(DRAINS[k], length_m=L or 100)
        ev = cad.evaluate(tid, params)
        cad.render(tid, params, formats=("dxf",))
        cases.append({"id": g["id"], "template": tid, "params": ev.params, "length_from_estimate": L is not None})
        ratios = {}
        if L:
            got: dict[str, float] = {}
            for r in ev.quantities:
                for key in ("CC 1:2:4", "CC 1:3:6", "Sand"):
                    if r.item.startswith(key):
                        got[key] = got.get(key, 0) + r.qty
            for key, want in est_totals(g["items"]).items():
                if want and key in got:
                    ratios[key] = got[key] / want
        table.append((g["id"], tid, ev.ok, len([c for c in ev.checks if c.level == "warning"]), ratios))
    (HERE / "cases" / "odisha.json").write_text(json.dumps(cases, indent=1))
    print(f"{'project':34} {'template':13} ok  warn  qty / estimate")
    within = n = 0
    for pid, tid, ok, warns, ratios in table:
        n += len(ratios)
        within += sum(1 for v in ratios.values() if 0.9 <= v <= 1.1)
        print(f"{pid[:34]:34} {tid:13} {'yes' if ok else 'NO ':3} {warns:4}  " + "  ".join(f"{k} {v:.2f}" for k, v in ratios.items()))
    print(f"\n{len(table)} projects expressed and drawn; {within}/{n} quantity comparisons within 10%")


if __name__ == "__main__":
    main(Path(sys.argv[1] if len(sys.argv) > 1 else "../golden"))
