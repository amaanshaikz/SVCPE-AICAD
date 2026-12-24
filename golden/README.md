# Golden Set v1.1: CC Road + Drain Projects (2 SVCPE client projects + 21 public Odisha projects)

Built 18 Dec 2026 from the **Odisha Panchayati Raj Project Management System (PPMS)**, a public government portal. Each work there publishes its estimate, abstract, rate analysis, drawing, location map and geo-tagged site photos.

## What's here
```
golden/
  golden_index.csv        one row per project (42): in_golden_set, tier, kind, place, lat/lng, grades, truth params, source page
  sheet_1-3.png           contact sheets of the 21 Odisha golden drawings
  svcpe_telangana/        the 2 SVCPE client projects (CLIENT-CONFIDENTIAL: do not publish or upload outside the Mumbai-region stack)
  ppms_odisha/            the 21 golden projects
  reserve/                19 projects with sketches, unusable drawings or weak estimates (same file layout)
  tools/                  est.py → index.py → verify.py rebuild everything; verify.py also files folders into ppms_odisha/ or reserve/
  ppms_odisha/NN_<kind>_<district>_<code>/
      golden.json         inputs (what the AI is given) + truth (what it should produce) + parsed estimate items
      meta.json           source URLs of every file
      drawing.*           cross-section drawing (PDF/JPG/PNG)
      estimate_doc.pdf    detailed estimate: No × L × B × D rows with Odisha SoR codes
      abstract_doc.pdf    abstract / cost summary
      analysis_doc.pdf    rate analysis      lead_doc.pdf   lead statement
      est_dpr.pdf         estimation DPR     ts_doc.pdf     technical sanction
      msrmt_doc.pdf       measurement book (as-built), where available
      location_map.*      site map
      worksite_photo.*, statusimage_*.jpg   geo-tagged site photos (before / during / after)
  raw/                    supplementary public files (see below)
```

## SVCPE client projects (Telangana): the most important records
These are SVCPE's own estimates with their AutoCAD section drawings. They match the target exactly: Telangana SoR 2026-27, municipal UIDF/TUFIDC works, M30 pavement design and SVCPE's drawing sheet. Score these first.

| ID | Project | What it contains |
|---|---|---|
| **T1_cc_bt_road_Shadnagar_UIDF** | Shadnagar Municipality, UIDF 2024-25, ₹970 lakh total (₹762.89 lakh works) | Drawing 04 with **4 typical sections**: 4 m CC overlay on damaged CC road (M30 150 / PCC M10 75), 4 m new CC road on gravel (M30 150 / PCC M10 75 / GSB 150), BT road widened 3.75 → 7.50 m (BC 30 / DBM 50 / WMM 225 / GSB 200), CC road widened 3.75 → 7.00 m. `roads.csv` lists **57 named roads** (ward, location, length, existing surface: 7,494 m in all), each a small design case: gravel → `cc_new`, damaged CC → `cc_overlay`. 25 estimate items with Telangana SoR codes and rates. |
| **T2_drain_Bodhan_TUFIDC** | Storm water drain, Ward 1, 192 m, TUFIDC, ₹10 lakh | Drawing 1: **0.45 × 0.45 m PCC M15 drain**, walls 230, 150 freeboard, base PCC M15 150 + PCC M10 150 + HBG chips 150, overall 0.91 m, 4 road crossings with RCC M30 cover slab. 12 estimate items. |

Each folder has `original_*.pdf` (as received), `estimate_doc.pdf` and `drawing.pdf` / `drawing.png` (split out), and `golden.json` with `truth.params_verified` and every estimate item (code, quantity, unit, rate, amount). Parsed items add up exactly to both estimate totals.

Notes:
- T1: drawing shows PCC M10 **100 mm** under the new CC road, the estimate uses **75 mm** (kept under `conflicts`). Transverse grooves are at 2.0 m spacing per the estimate.
- T2: the estimate does not name the town; **Bodhan** comes from the drawing's file path. Please confirm with the client.
- lat/lng for both is the town centre, not the work site. No site photos or survey came with these files.

## The 21 Odisha public projects (`in_golden_set = yes`)
Every golden project has a **proper drawing** (printed CAD-style section with dimensions, no hand sketches) and a good estimate. All 21 have truth **verified by eye** from the drawing and estimate in `truth.params_verified`.

| Type | Count | IDs |
|---|---|---|
| CC road with cutoff walls | 13 | 02, 03, 04, 16, 24, 29, 30, 31, 32, 33, 34, 35, 36 |
| CC road, no cutoff walls | 3 | 17, 21, 22 |
| Open drain, RCC / CC base | 2 | 11, 14 |
| Open drain, mass concrete walls | 3 | 37, 38, 39 |

(Roads: 16, drains: 5. #02–#04 are named "road with drain" on the portal but their drawings show only the road.)

**Reserve (19 projects, `reserve/`):** hand sketches (06–10, 12, 13, 19, 20, 26), unusable drawings (01, 05, 15, 23, 27, 28, 40), and clean drawings with weak estimates (18, 25). Keep them for testing how the parsers cope with bad input; they are not scored.

**Where the drawing and estimate disagree** (7 projects: 31–36 and 38), the drawing is usually a block-level standard sheet while the estimate is specific to the project. Truth uses the **estimate** value, and the drawing value is kept under `conflicts` in `params_verified`.

Spread: 12 districts.

## How to use it
1. **Input** = `golden.json → inputs`: work name, place, lat/lng, site photos, location map. Hide the drawing and estimate.
2. The system proposes a template + parameters (width, CC 1:2:4 / 1:3:6 thickness, sand, cutoff walls, drain clear size, wall thickness...).
3. **Score** against `truth.params_verified`:
   - Right template.
   - Width within ±0.15 m.
   - Layer thicknesses exact or justified.
   - Drain clear size within ±50 mm.
4. **Parser tests:** feed `drawing.*` + `estimate_doc.pdf` and check the extracted parameters equal the truth (for conflict fields, either value with the conflict flagged counts as correct). The reserve projects are hard cases.

## Known data issues (these are realistic; the client archive will have the same)
- **Mixed units:** estimates mix feet and metres (a "12"-wide road = 12 ft). Units must be inferred per row.
- **Copied rows:** some estimates reuse the same dimensions across items (#18).
- **Reused drawings:** templates and sketches are shared across projects (#21/#22, #29/#30/#35, #19/#20, #01/#23).
- **Drawing ≠ estimate:** standard drawings are often attached unchanged, so width and layer thicknesses can differ from the estimate (see `conflicts`).
- **Name ≠ drawing:** #02 is named "road with drain" but the drawing is a CC road with cutoff walls.
- **Poor scans:** most drawings on the portal are phone photos or hand sketches; only about 1 in 6 is a proper drawing. The **estimate is the more reliable source of dimensions**.

## Limits of this stand-in
- **Odisha, not Telangana** (all but T1/T2): different SoR codes (AR0307 etc.) and village-scale works (₹1–20 lakh), simpler than SVCPE's TUFIDC/UIDF packages.
- No DWG files and no survey data, so it can't test DWG parsing or chainage earthwork. The client sample is still needed for those.
- **Few drains, no real road-with-drain:** about 90% of the road and drain works on the portal are plain CC roads, and most drain drawings are sketches. After scanning 75 listing pages, only 5 drains have proper drawings, and no road-with-drain project has a proper drawing of both. The client sample should fill this gap.
- Truth is not yet engineer-signed. Have one engineer review the 21 records, especially the `conflicts` (about 2 hours).

## Supplementary files in `raw/`
| File | Use |
|---|---|
| odisha_ccroad_tech_eval.pdf (IIT Bhubaneswar, 67 pp) | Typical CC road sections by soil type: **design rules** |
| irc_sp62_2014_cc_rural.pdf | IRC:SP:62 CC pavements for low-volume roads: **design rules** |
| mcgm_cc_passage_typical_xs.pdf | Urban CC road with footpath-cum-drain typical sections (Mumbai) |
| rewa_ccroad_rccdrain_est_siteplan.pdf | MP municipal CC road + RCC drain estimate with site plan |
| bihar_guthani_pcc_road_drain.pdf | Bihar PCC road + drain estimate (feet units) |
| gmda_rcc_drain_note.pdf | Gurugram 0.60×0.90 RCC drain estimate note (91 pp) |
| tnrd_ccroad_options.pdf | Tamil Nadu cost/km for CC road options, with and without drains |
| rajasthan_ccroad_estimate.pdf | Actually a **BT road** estimate (3 km); not CC |
| odisha_est_*.pdf, odisha_drg_*.pdf | Early single PPMS samples (superseded by the folders above) |

## Scaling up later
The PPMS public asset list has about 5,500 pages (about 55,000 works). The scripts used here (scan → filter by name → check documents → download) can pull hundreds more CC road/drain projects for bulk testing at a polite rate.
