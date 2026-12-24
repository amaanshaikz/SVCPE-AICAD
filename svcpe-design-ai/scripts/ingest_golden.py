"""Load the golden set into the design library (projects + design records + SVG previews + embeddings).

    .venv/bin/python scripts/ingest_golden.py ../golden

Safe to re-run: records are upserted by (org, label). Embeddings are added when VOYAGE_API_KEY is set.
New SVCPE projects are added the same way: a golden.json for the project and an eval case with its parameters.
"""
from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "services" / "api"))

import cad  # noqa: E402
from cad.draw import Meta  # noqa: E402

from app import db  # noqa: E402
from app.auth import ensure_org  # noqa: E402
from app.search import embed  # noqa: E402
from app.storage import storage  # noqa: E402

SVCPE = {
    "T1_cc_new": ("T1_cc_bt_road_Shadnagar_UIDF", "Shadnagar Municipality", "UIDF",
                  "New 4.0 m CC internal roads in municipal wards (urban residential streets), M30 vacuum-dewatered "
                  "pavement on PCC M10 and GSB, earthen shoulders, transverse and longitudinal joints."),
    "T1_cc_overlay": ("T1_cc_bt_road_Shadnagar_UIDF", "Shadnagar Municipality", "UIDF",
                      "CC overlay of an existing ward road: dismantle 150 mm of old surface, M30 CC on PCC M10 over the "
                      "existing compacted base."),
    "T1_bt_widen": ("T1_cc_bt_road_Shadnagar_UIDF", "Shadnagar Municipality", "UIDF",
                    "Widening of an existing 3.75 m road to 7.5 m two-lane BT road from the R&B road: BC on DBM on WMM "
                    "on GSB, gravel shoulders, prime and tack coats."),
    "T1_cc_widen": ("T1_cc_bt_road_Shadnagar_UIDF", "Shadnagar Municipality", "UIDF",
                    "Widening of an existing road to 7.0 m CC: M30 over the full width, PCC M10 and GSB under the "
                    "widened part only, gravel shoulders."),
    "T2_drain_450": ("T2_drain_Bodhan_TUFIDC", "Bodhan Municipality", "TUFIDC",
                     "Open PCC M15 storm-water side drain 0.45 x 0.45 m along a ward street, replacing an old rubble "
                     "drain, with RCC M30 cover slabs at road crossings."),
}
STRUCTURE = {"road_section": "road", "rect_drain": "drain", "road_with_drain": "road_with_drain"}


def records(golden: Path):
    for c in json.loads((ROOT / "eval" / "cases" / "svcpe.json").read_text()):
        folder, place, agency, context = SVCPE[c["id"]]
        g = json.loads((golden / "svcpe_telangana" / folder / "golden.json").read_text())
        yield ("svcpe", folder, g, place, agency, f"SVCPE {c['id']}", c["template"], c["params"], context, "estimate_doc.pdf")
    for c in json.loads((ROOT / "eval" / "cases" / "odisha.json").read_text()):
        g = json.loads((golden / "ppms_odisha" / c["id"] / "golden.json").read_text())
        context = f"{g['inputs'].get('text') or g['name']} ({g.get('kind', '')}, rural Odisha, reference only)"
        yield ("odisha_ppms", c["id"], g, g.get("gp") or g.get("block"), "Odisha PPMS", f"Odisha #{c['id'][:2]}",
               c["template"], c["params"], context, "estimate_doc.pdf")


async def main(golden: Path) -> None:
    await db.pool.open(wait=True)
    org = await ensure_org()
    n = 0
    for source, ext_id, g, place, agency, label, tid, params, context, src in records(golden):
        proj = await db.fetch_one(
            """insert into project (org_id, source, ext_id, name, agency, scheme, district, place, lat, lng, meta)
               values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
               on conflict (org_id, source, ext_id) do update set name = excluded.name, meta = excluded.meta returning id""",
            org, source, ext_id, g["name"][:500], agency, g.get("scheme"), g.get("district"), place,
            float(g["lat"]) if g.get("lat") else None, float(g["lng"]) if g.get("lng") else None,
            db.J({"note": g.get("note", ""), "source": g.get("source", ""), "sanctioned_inr": g.get("sanctioned_inr")}))
        ev = cad.evaluate(tid, params)
        rec = await db.fetch_one(
            """insert into design_record (org_id, project_id, label, template_id, structure, params, summary, context,
                                          quantities, source_file)
               values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
               on conflict (org_id, label) do update set params = excluded.params, summary = excluded.summary,
                 context = excluded.context, quantities = excluded.quantities, template_id = excluded.template_id
               returning id""",
            org, proj["id"], label, tid, STRUCTURE[tid], db.J(ev.params), ev.summary, context,
            db.J([q.model_dump() for q in ev.quantities]), src)
        svg = cad.render(tid, ev.params, Meta(project=g["name"][:120], status="REFERENCE DESIGN"), ("svg",))["svg"]
        path = f"{org}/records/{rec['id']}.svg"
        await storage.put(path, svg, "image/svg+xml")
        await db.execute("update design_record set preview_path = %s where id = %s", path, rec["id"])
        n += 1
        print(f"  {label:22} {tid:13} {ev.summary[:80]}")
    rows = await db.fetch("select id, label, summary, context from design_record where org_id = %s and embedding is null", org)
    vecs = await embed([f"{r['label']}: {r['summary']}. {r['context']}" for r in rows], "document") if rows else None
    if vecs:
        for r, v in zip(rows, vecs):
            await db.execute("update design_record set embedding = %s::vector where id = %s", "[" + ",".join(map(str, v)) + "]", r["id"])
    print(f"{n} design records loaded; embeddings: {'added ' + str(len(vecs)) if vecs else 'skipped (no VOYAGE_API_KEY)'}")
    await db.pool.close()


if __name__ == "__main__":
    asyncio.run(main(Path(sys.argv[1] if len(sys.argv) > 1 else ROOT.parent / "golden").resolve()))
