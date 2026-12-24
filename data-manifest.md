# Data Manifest: What to Collect and Ingest (Design Prototype)

Goal: the smallest **correct** dataset that lets the AI find similar past designs, take their parameters, adapt them to a new site, and draw them in AutoCAD. Estimates are taken **lightly** (dimensions + context only).

---

## A. Client archive (the main source, about 80% of the value)

### A1. Which work types first
| Priority | Structure type | Why |
|---|---|---|
| 1 | **CC road** (rural / colony) | Most frequent, simple template, clean parameters |
| 1 | **CC / RCC drain** (rectangular, with or without cover slab) | Most frequent; drain + road often come together |
| 2 | **BT road** (new / widening / overlay) | High value, layered crust |
| 2 | **Storm water drain (SWD)** (bigger sections, outfall) | Same family as drains, more hydraulics |
| 3 | **Culverts** (pipe / slab / box) | Appear inside road and drain projects |
| 3 | **Shed, toilet** (small buildings) | Different template family; do after roads and drains |

### A2. How many
| Stage | Projects | Per project |
|---|---|---|
| **Golden set** (hand-checked, used for testing) | 5 already in hand + 10–15 more | Every file, verified by an engineer |
| **Prototype set** | **15–30 per priority-1 type** (about 50–80 projects in total) | DWG + estimate Excel + PDF set |
| **Full archive** | Everything | Light index only, deep parsing on demand |

### A3. Selection rules (pick a *spread*, not just the latest)
- **Different contexts:** urban/rural, black cotton vs red soil, flat vs undulating, narrow lane vs wider road, with and without a drain alongside.
- **Different sizes:** road widths 3.0 / 3.5 / 3.75 / 4.0 / 5.5 / 7.0 / 7.5 m; drains 0.3 / 0.45 / 0.6 / 0.9 / 1.2 m.
- **Different agencies:** TUFIDC, UIDF, municipalities, MUDA, PR, R&B.
- **Recent years:** prefer 2022–2026, so the standards and SoR are current.
- **Complete sets only:** a project needs at least a **DWG (or PDF drawing) + an estimate**. Skip drawing-only or estimate-only projects in the prototype set.
- **Executed or sanctioned versions** over drafts. If there are revisions, take the final one and note the revision.

### A4. Files to pull for each project
| File | Format wanted | Use |
|---|---|---|
| Drawings: typical cross-section, plan, L-section, structural details | **DWG** (original, not PDF) | Design parameters, templates, layer and block style |
| Estimate | **Excel original** (.xls/.xlsx) | Measurement rows (L×B×D), header context |
| Printed estimate + drawings | PDF | Backup, and a check against the Excel |
| DPR / report, if one exists | Word/PDF | Site context (soil, traffic, reason for the design) |
| Survey data (levels, total station) | CSV / Excel / DWG | Chainage levels for the road and drain prototype |
| Site photos, if any | JPG | Context for the AI |

### A5. Firm-wide standards (once, not per project)
- Their **AutoCAD template (.dwt)**, **layer standard**, **block library** (title block, north arrow, symbols), text and dimension styles.
- Any internal "typical sections" folder the drafters copy from. These are often the real templates.
- **Telangana SoR 2026-27** + **Standard Data** in Excel (needed later for estimation; cheap to collect now).

---

## B. Public references (for rules, checks and template standards)
Mark = **D** download now · **R** reference only (read, don't ingest) · **L** later.

| # | Source | Format | Mark | Use |
|---|---|---|---|---|
| 1 | [PMGSY-III DPR Template](https://uprrda.org/wp-content/uploads/2024/05/DPR_Template_PMGSY_III.pdf) | PDF | D | Road cross-section formats; DPR layout later |
| 2 | [AP PR G.O.Ms.91 CC road guidelines](https://etcsrikalahasti.ap.gov.in/assets/PDF/CC_Roads_tecnical_2015PR_MS91.pdf) | PDF | D | **CC road thickness by soil type → design rule** |
| 3 | [TNRD type designs: Drain, Roads & Bridges, Cross Section, toilets, sheds](https://tnrd.tn.gov.in/buildings_design.html) | PDF | D | Cross-check templates (drain, CC road, toilet, shed) |
| 4 | [IRC:SP:42-2014 Road drainage](https://law.resource.org/pub/in/bis/irc/irc.gov.in.sp.042.2014.pdf) | PDF | D | Drain sections and sizing → rules |
| 5 | [IRC:86-2018 Urban roads](https://law.resource.org/pub/in/bis/irc/irc.gov.in.086.2018.pdf) | PDF | D | Urban cross-sections, footpaths |
| 6 | [IRC:SP:13-2004 Small bridges & culverts](https://law.resource.org/pub/in/bis/irc/irc.gov.in.sp.013.2004.pdf) | PDF | L | Culvert rules (priority 3) |
| 7 | IRC:SP:20 Rural roads manual / IRC:SP:72 (low-volume pavement) / IRC:37 (flexible pavement) | PDF (buy from IRC) | D | Pavement thickness rules for CC and BT roads |
| 8 | [NHAI Highway Drawings set](https://nhai.gov.in/nhai/Doc/29sep17/9.%20Highway%20Drawings.pdf) | PDF | R | Drawing sheet layout example |
| 9 | [Cuddalore SWD DPR](https://documents1.worldbank.org/curated/en/898801510829532344/pdf/SIA-cuddaloreReport.pdf) | PDF | L | SWD design criteria (priority 2) |
| 10 | [Toilets 2.0 (MoHUA)](https://nfssmalliance.org/reports/download/toilets-20-compendium) | PDF | L | Toilet templates (priority 3) |
| 11 | [Uttarakhand PWD raw CAD (Type I–V)](https://pwd.uk.gov.in/document-category/buildings/) | CAD | R | Test file for the DWG parser only |
| 12 | Telangana e-procurement NIT attachments (municipal CC road / drain) | PDF/Excel | L | Extra Telangana examples if the archive is thin |

Public files feed **rules and checks**, not the similarity library. The library should be the client's own work.

**Download status (18 Dec 2026), in `reference/`:**
| File | Pages | Status |
|---|---|---|
| 01_PMGSY-III_DPR_Template.pdf | 128 | ✅ text-readable |
| 02 AP G.O.Ms.91 CC roads | – | ❌ site unreachable; retry later or get a copy from the client |
| 03_TNRD_Rural_Roads_Bridges_Handbook.pdf | 520 | ✅ pavement (CBR, thickness, sub-base), drains, pipe/slab/box culverts, type designs (pp. 513–515) |
| 04_IRC_SP42-2014_Road_Drainage.pdf | 148 | ✅ |
| 05_IRC86-2018_Urban_Roads.pdf | 52 | ✅ |
| _not_relevant/ (TNRD "Drain", "Cross Section") | 1 each | ⚠️ building plinth drain and building section, **not** road designs; kept aside |

---

## C. What gets extracted (phase 1)
| From | Extract | Into table |
|---|---|---|
| Every file | path, type, project name, place, agency, year, work type, 3-line summary, embedding | `file_index` |
| DWG / PDF drawing | structure type, template id, **parameters** (JSON), layers, title block, thumbnail | `design_record`, `drawing_asset` |
| Estimate Excel | header (name of work, place, agency, budget, length), **measurement rows L×B×D** | `project`, `estimate_measure` |
| DPR / notes / engineer | soil, traffic, terrain, ROW, outfall, urban/rural | `site_context` |
| Template code | derived quantities | `quantity_row` |
| Codes / guidelines | thickness and size rules | `rules/*.md` (reviewed) |

Not now: rates, SoR codes, rate analysis, abstracts, add-ons.

---

## D. How to mark files
Use [file-marking-sheet.csv](file-marking-sheet.csv): one row per file. An engineer or intern fills it in while copying the files into this layout:

```
archive/
  <year>_<agency>_<place>_<short-name>/
    drawings/   *.dwg  *.pdf
    estimate/   *.xlsx *.pdf
    report/     *.docx *.pdf
    survey/     *.csv  *.xlsx
    photos/     *.jpg
```
