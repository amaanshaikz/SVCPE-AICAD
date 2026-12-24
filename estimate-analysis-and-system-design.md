# Client Estimates: Analysis, Validation & End-to-End System Design

_17 Dec 2026. Based on 5 sample estimates from the client (SVCPE, Hyderabad). Part 4 of the research._

---

## 0. What was reviewed

| File | Work | Client / scheme | Total | Pages |
|---|---|---|---|---|
| EST-SWD-07122026 | Storm water drain 0.45×0.45, 192 m | TUFIDC (Telangana) | ₹10.00 L | 6 (5 estimate + 1 drawing) |
| EST CC RD CUM BT RD | CC roads 7,494 m + BT road widening 530 m + CC widening 280 m, Shadnagar | Municipality / UIDF | ₹970 L | 19 |
| SWD CUM DRAIN | Master estimate: Pkg-1 (above) + CC roads wards 15–28 (4,396 m) + drains 5,442 m | Shadnagar / UIDF 2024-25 | ₹1,670 L | 29 |
| SHED St2 | Multipurpose shed 8 × 19.92 m (RCC frame, steel truss) + electrical + sanitary | Kosgi Municipality / Nagarabhivrudhi | ₹30 L | 28 (incl. 9 drawings) |
| TOILET ST3 | School toilet block 3.36 × 2.60 m + electrical + sanitary | MUDA (Mahabubnagar) | ₹5 L | 16 (incl. 4 drawings) |

**Coverage:** the text of every page of all 5 files was extracted and read. The measurement rows, quantities, rates, amounts and abstracts were all checked line by line, and the arithmetic was verified by script. The long SOR item descriptions were skimmed, not proof-read. Drawing pages were checked visually for 5 representative sheets (drain section, road cross-sections, shed plan, truss/purlin layout, location plan). The rest were read as extracted text only (dimension labels).

---

## 1. How they build an estimate (reverse-engineered)

### 1.1 Document structure (identical across all 5)
```
Cover page (Govt of Telangana / ULB / name of work / estimated amount / date)
└─ GENERAL ABSTRACT  (A works → B statutory provisions → C other provisions → round total)
   └─ Sub-estimates, one per component (civil / electrification / sanitary / roads / drains)
      └─ DETAILED & ABSTRACT ESTIMATE (one table, combined):
         Item no | SOR code + full SOR description
                 | measurement rows: description · Nos (a × b) · L · B · D · Qty  (negative rows = deductions)
                 | item total qty · unit · rate · per · amount
      └─ Sub-estimate total, "Say ₹ x.xx Lakhs"
   └─ Supporting sheets (steel take-off, painting area)
└─ Drawings (plan, typical sections, truss details, RCC details, location plan)
```

### 1.2 The estimate is budget-driven (top-down)
Every total is a round number (₹5 L, ₹10 L, ₹30 L, ₹970 L, ₹1,670 L), and **"unforeseen items / contingency" is the balancing figure** that closes the gap. In practice they get a sanctioned amount and size the scope (stretches, lengths, specifications) to fit it. **The system must support "fit scope to budget", not just "cost this scope".**

### 1.3 General abstract rules (vary by agency)
| Provision | TUFIDC drain | Shadnagar roads | Kosgi shed | MUDA toilet |
|---|---|---|---|---|
| NAC | 0.1% of A | 0.1% | 0.1% | 0.1% |
| Labour cess | 1% | 1% | 1% | 1% |
| Seigniorage | 1% | **1.5%** (shown as LS) | 1% | 1% |
| DMF 30% + SMET 2% + permit 80% | 112% of seigniorage | same | same | same |
| GST 18% on | A + above | A + above | A + above | A + above |
| Consultancy (incl. GST) | 0.7%×1.18 = 0.826% | 1.75%×1.18 = 2.065% (pkg) / 1.5%×1.18 = 1.77% (master) | "2% + 18% GST" | 2%×1.18 = 2.36% |
| TPQC / QC | 0.5% | 1% | 1% | 1% |
| A&S charges | 3% | – | – | – |
| Guarantee commission | 2% | – | – | – |
| TUFIDC advance fee | 0.1% | – | – | – |
| Contingency | balancing LS | balancing LS | balancing LS | balancing LS |

→ Store these as **abstract templates per agency/scheme**, versioned.

### 1.4 Rate source
- **Telangana SoR 2026-27** (header: steel ₹55,000/MT, cement ₹5,500/MT, bitumen VG-30 ₹84,092/MT, RS-1, CSS-1).
- Item code families: `RBR-*` (roads/bridges/drains), `BLD-CSTN-*` (buildings), `BLD-ELEC-*` / `Elec.SoR` (electrical), `TBSC-*` / `TBSP-*` (doors/windows, sanitary), with APSS / MoRTH / MoRD clause references.
- The **same code carries different rates in different estimates**. Steel is ₹75.88, ₹79.46, ₹85.42 or ₹87.51/kg; M15 PCC is ₹5,757.61 or ₹6,300.72; sand filling is ₹2,007.73 or ₹1,566.09. So rates come from a rate analysis (Standard Data × current material prices, leads), not a fixed table. The system needs a **rate-analysis engine with a dated material price base**, not just an SOR lookup.

### 1.5 Quantity rules they use (the "hidden knowledge" to encode)
| Rule | Value seen |
|---|---|
| Excavation split | 70% mechanical / 30% manual (drains) |
| Carting of surplus | 70% of excavation + 100% dismantling (Pkg-1 CC); 50% of excavation (BT, drains); 50% + 100% dismantling (Pkg-2) |
| Backfill (buildings) | excavation − (PCC + footings + pedestals + columns + masonry below GL) |
| Steel from concrete | kg per cum: footing 70, pedestal 60, plinth beam 100, column 120, lintel 60, slab 70–120, roof beam 90, drain crossing slab 110–120 |
| Dismantling of existing drain | assumed % of length (10% small SWD, 5% master) |
| CC road typical section (4 m) | excavation 4.20 × 0.225, GSB 4.20 × 0.15, PCC M10 4.10 × 0.075, M30 4.00 × 0.15, shoulders 2 × 0.50 × 0.1125 |
| Damaged CC road | dismantle 0.15 thick, then PCC + M30 on full width (no GSB) |
| BT road (7.5 m) | GSB 200, WMM 225, prime coat, DBM 50, tack coat, BC 30, thermoplastic marking |
| Groove cutting | transverse every ~2 m (Pkg-1) / ~1.85 m (Pkg-2) + 1–2 longitudinal lines |
| Drain 0.45 × 0.45 | outer width 0.91, layers stone chips / M10 / M15 base, walls 2 × 0.23 × ~0.53, benching, RCC crossing slabs |
| Electrical / pipes | +10–15% wastage on conduit and wire lengths |
| Openings schedule | each D/W/V size re-used for masonry, plaster, lintel and painting deductions |

### 1.6 Two kinds of work, two input styles
1. **Linear works** (CC road, BT road, drain): input = a **list of stretches** (ward → from–to → length → width → existing condition: gravel / damaged CC / BT) + a **typical section**. Quantity = section × length. There's **no chainage-wise survey** in these samples: depths are typical or average values.
2. **Buildings** (toilet, shed): input = a **plan** (wall centre-line lengths, rooms, openings, column grid, foundation type) + a **specification set** (flooring, doors, windows, roof).

Electrical and sanitary sub-estimates = **point/fixture counts × standard item templates**.

---

## 2. Validation findings

All 162 item lines pass **qty × rate = amount**, and every abstract total ties out (the three master-estimate packages add to ₹13,12,87,628.56 exactly). The errors are in **quantities, units and consistency between drawing and estimate**, which is exactly what automation would prevent.

Rupee impacts below are my estimates under the stated assumption. The engineers should confirm each one.

### High
| # | Estimate | Finding | Approx. impact |
|---|---|---|---|
| 1 | Shed, item 17 | Double-leaf main door: qty entered as **3.78 (its area)** in unit **"Each"** at ₹17,324.27 each | Overstated ≈ ₹48,000 if 1 door |
| 2 | Toilet electrical, item 11 | **30 nos** 22 W LED tube lights for a 3.36 × 2.60 m block that has only 2 light points | Overstated ≈ ₹17,600 if 2 |
| 3 | CC + BT road, items 12–18 | Drawing 04 shows a **full new 7.5 m crust** (GSB 200 / WMM 225 / DBM 50 / BC 30). The estimate **excavates only the 3.75 m widening** but lays GSB/WMM/DBM/BC on the full 7.5 m. Either excavation or dismantling of the existing 3.75 m is missing (~994 cum), or GSB/WMM are over-provided on the existing half (~₹7.8 L GSB + ₹10.6 L WMM). | Up to ~₹18 L either way; needs a scope decision |
| 4 | Shed steel sheet | Bottom chord SHS 72×72×5 taken at **3.73 kg/m** (the weight of 50×50×2.6); actual ≈ 10 kg/m. Purlins and tie beams taken **16 m** long vs building 19.92 m (drawing 07: 19.61 m). **5 trusses** vs **6** on drawing 07. Roof sheeting **8 × 16 = 128 m²** vs ~159 m² footprint. | Under-estimated ≈ ₹60–90k combined |
| 5 | Shed abstract | Consultancy "2% + GST 18%" computed as **2.18%** instead of 2.36% (the toilet estimate does it correctly) | Under ₹4,280 |
| 6 | Toilet | Slab drawing (page 15) says **S1 = 125 mm**; estimate uses **150 mm** | Small, but a drawing/estimate mismatch |

### Medium: consistency and quality
7. **Road marking unit:** thermoplastic marking measured in m² (L × 0.10 m) but labelled **"Cum"**. The amount is fine, the unit is wrong.
8. **Small SWD carting:** label says "100% dismantled + 50% of excavated", but the value is 50% of only the *mechanical* part (64.76 vs 90.31 cum).
9. **Mixed SOR labels:** the master abstract says **"SoR 2025-26"**, while Pkg-1 says **"SoR 2026-27"**, with identical rates.
10. **Big drain:** M10/M15 base taken **0.71 m** wide while walls are 0.91 m outside and the small SWD uses 0.91 everywhere. Excavation depth 1.35 m vs a ~0.98 m structure.
11. **Toilet dado:** 62.82 m² of dado (perimeters 5.20 + 9.20 m) **exceeds the internal plaster area (44.12 m²)** of a 3.36 × 2.60 block. It deducts 4 × D2 doors when only 2 × D1 exist. Ventilator deduction is 1.80 × 0.50 vs actual 0.60 × 0.45.
12. **Shed opening sizes inconsistent between items:** main door 1.80 vs 1.20 wide, ventilator 0.60 vs 0.75 vs 0.45 × 1.20. The dado description says "15 cm height" but is measured at 1.80 m (copy-paste description).
13. **Hidden rounding:** toilet PCC shows 1.26 cum but the amount implies 1.2552 (the calculation gives 1.2588).
14. **Drawing reuse:** the SWD drain drawing still carries another project's file path (Bodhan / TUFIDC) and a blank project name.
15. **Rules vary between packages:** groove spacing (~2 m vs ~1.85 m, 1 vs 2 longitudinal lines) and carting % differ between packages of the same project.
16. **Electrical:** a 10% "wastage" is added to the *count of points* (6 → 7).

**What this shows:** the engineering logic is sound and repeatable. The errors come from **copying templates and typing the same dimension in several places**. One project data model (each opening, length or section defined once and reused everywhere), plus an automatic checker, removes almost all of them.

---

## 3. Their biggest asset: the archive of past work

"Tons of data and templates" changes the strategy. **Don't start from IRC codes. Start by mining their own history.** Their past estimates already encode their item choices, measurement habits, agency abstract rules and rates, and those got approved by departments.

What to harvest from each past job:
| Extract | Becomes |
|---|---|
| Work type, agency, scheme, place, year, total | Project index (searchable) |
| Each item: SOR code, description, unit, rate, date | **Item and rate library** (with price history) |
| Measurement rows | **Quantity rules per work type** (e.g. "CC road on gravel → these 9 items with these width and depth formulas") |
| General abstract | **Agency abstract templates** |
| Typical sections, building plans (DWG) | **Parametric drawing templates** |
| Supporting sheets (steel, painting) | Calculator modules |

**Important:** ask for the **Excel and DWG originals, not PDFs.** The PDFs were printed from Excel. The Excel formulas *are* the rules, and they can be extracted almost automatically.

---

## 4. End-to-end system design

### 4.1 Principle
> **The AI talks and chooses; deterministic engines calculate; the engineer approves.**

An LLM must never "generate numbers". It collects inputs, finds the closest past project, proposes items and assumptions, and explains. Every quantity and rupee comes from code that can be traced back to a formula and an SOR entry. That is the only way the output is defensible before a department and under the consultant's liability.

### 4.2 Architecture: 8 modules

```
                ┌──────────────────────────────────────────────┐
   Engineer ──► │ 1. CHAT + FORMS (web app)                     │
                │    LLM agent with tools; asks only for        │
                │    missing inputs; shows previews              │
                └───────────────┬──────────────────────────────┘
                                │ tool calls
   ┌────────────────────────────┼──────────────────────────────────────┐
   ▼                            ▼                                      ▼
2. KNOWLEDGE BASE          3. PROJECT DATA MODEL                  4. CAD MODULE
 - past projects index      (single source of truth, JSON/DB)      - IN: read DWG/DXF
 - item library + rates      stretches / sections / rooms /          (layers, blocks,
 - work-type recipes          openings / fixtures / budget            polylines → lengths,
 - agency abstract templates                                          areas, openings)
 - Telangana SoR + data                                              - OUT: generate DXF/DWG
   (rate analysis)                                                     sections, plans,
                                                                       title blocks
                                │
                                ▼
                     5. QUANTITY ENGINE
                     recipes × data model → measurement rows
                     (L × B × D, deductions, % rules, steel ratios,
                      chainage-wise earthwork when survey exists)
                                │
                                ▼
                     6. RATE & ESTIMATE ENGINE
                     SOR rate / rate analysis (material base date, leads)
                     → detailed estimate → sub-estimates → general abstract
                     → contingency balancing / fit-to-budget
                                │
                                ▼
                     7. VALIDATOR (rule checks, like section 2)
                     units, qty×rate, drawing↔estimate, ratios, % vs history,
                     outlier rates, missing companion items
                                │
                                ▼
                     8. OUTPUT GENERATOR
                     Excel in their exact layout · PDF · DXF/DWG drawings ·
                     BOQ for e-tender · DPR/report sections (Word)
```

### 4.3 How a job flows (example: "CC roads, Shadnagar, ₹970 L")
1. **Engineer types:** "CC roads and BT widening for Shadnagar, UIDF, budget 970 lakhs, list attached."
2. **Agent:** finds the 3 most similar past projects (agency, work type, size) and proposes the **recipe** (typical sections, items, % rules) and the **abstract template** (UIDF / municipality).
3. **Inputs:** the stretch list is read from Excel or a photo/PDF of a handwritten list, or typed in chat. The agent only asks for gaps, e.g. "Ward 19: condition for 3 stretches?"
4. **Quantity engine** produces all measurement rows. **Rate engine** prices them with SoR 2026-27 on the chosen material base date.
5. **Fit to budget:** the agent shows "₹954 L, contingency ₹16 L" or, if over budget, "₹1,012 L: drop or shorten which stretches?"
6. **Validator** runs. Warnings like #3 above are shown before anything is printed.
7. **CAD module** generates typical cross-sections, a location plan with stretch labels, and title blocks (project name, drawing no., date) **filled from the data model**. That makes finding #14 impossible.
8. **Engineer** reviews in a side-by-side view (data → Excel preview → drawings), edits, approves. The output is Excel + PDF + DWG in their house format.

For **buildings**, step 3 becomes either:
- **(a) Read their DWG plan:** walls, openings and columns on agreed layers/blocks → lengths, areas, openings schedule; or
- **(b) Parametric:** for repeat types (toilet blocks, sheds, compound walls, classrooms), the engineer gives L × B, rooms and spec level, and the system generates both the plan and the quantities.

### 4.4 How the AutoCAD link should work (realistic order)
1. **Generate drawings (output):** Python + ezdxf writes DXF for typical sections, location plans and standard buildings. No AutoCAD licence is needed on the server, and engineers open the files in AutoCAD.
2. **Read drawings (input):** DXF parsing of their plans. This needs a **layer/block standard** (e.g. `WALL-230`, `WALL-115`, `DOOR-D1`, `WIN-W1`, `COL-C1`). That's a one-time CAD standard for their draughtsmen, and it pays off quickly.
3. **Optional AutoCAD .NET plug-in** later: a palette inside AutoCAD ("Send to estimate", "Update drawing from estimate") for engineers who live in AutoCAD.
4. **Chainage-wise earthwork** (survey CSV → cross-sections → cut/fill) only when they take on larger road DPRs. The current municipal jobs use typical sections × length.

### 4.5 Build order (MVP first)
| Phase | Scope | Why first | Rough effort* |
|---|---|---|---|
| **0. Data harvest** | Collect 50–200 past Excel estimates + DWGs + current SoR Excel; parse into item library, recipes, abstract templates | Everything else depends on it | 3–4 weeks |
| **1. Linear works MVP** | CC road, BT road, drains: stretch list → full estimate in their exact Excel/PDF format + validator + fit-to-budget | 3 of 5 samples, ~₹13 Cr of value, simplest geometry, most repetitive | 6–8 weeks |
| **2. Chat agent + similar-project search** | LLM intake, gap questions, recipe suggestion, explanations | Turns the engines into a product | 3–4 weeks |
| **3. Drawing generation** | Typical sections, location plan, title blocks (DXF) | Removes copy-paste drawing errors | 3–4 weeks |
| **4. Buildings** | Parametric toilet/shed types + DWG plan reading with layer standard; electrical/sanitary templates | More variety, needs the CAD standard | 8–10 weeks |
| **5. Large road DPRs** | Survey import, chainage-wise earthwork, DPR document assembly, BOQ export | For bigger contracts later | later |

*Effort assumes 1–2 developers plus part-time time from one of their senior estimators. The estimator's time is the critical resource: they validate the recipes.

### 4.6 Tech stack (suggested)
- **Backend:** Python (FastAPI), PostgreSQL (SoR, item library, projects), openpyxl (Excel in their layout), ezdxf (DXF), LibreOffice headless (PDF).
- **AI:** Claude (claude-opus-5-5 for agent and planning, claude-haiku-5-5 for bulk document parsing) with tool calling into the engines. Retrieval over past projects (embeddings on name of work, agency, items).
- **Front end:** web app with a chat panel + an editable estimate grid + drawing preview.
- **Later:** AutoCAD .NET plug-in (C#).

### 4.7 Is it "one AI" or many? The optimal split
Not one big model and not a swarm of agents. **One conversational agent with ~10 well-defined tools** is the optimal shape:
`search_past_projects`, `get_recipe`, `set_project_inputs`, `compute_quantities`, `price_items`, `build_abstract`, `fit_to_budget`, `validate`, `generate_drawings`, `export_documents`.

Two **offline pipelines** support it: (1) **archive ingestion** (parse old estimates → library) and (2) **SoR update** (load each new SoR or material price base). All the intelligence about *how this firm works* lives in the recipes and templates mined from their archive, where it can be inspected and corrected.

---

## 5. What to ask the client for next
1. **Excel originals** of these 5 estimates + **50+ past estimates** across work types and agencies.
2. **Telangana SoR 2026-27** (and 2025-26) in Excel, plus their **rate-analysis sheets** (Standard Data with material base prices and leads).
3. **DWG files** for the same projects. Do they follow any layer naming?
4. **Abstract rules per agency** (TUFIDC, UIDF, municipality, MUDA, others): which percentages, and when they change.
5. One senior estimator's **2–3 hours** to confirm the rules in section 1.5 and the findings in section 2.
6. Typical **output formats each department demands** (cover page, signatures, BOQ for e-tender portal).
