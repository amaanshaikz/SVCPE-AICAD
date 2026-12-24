# Production Plan: SVCPE Design AI

An AI-assisted CAD design platform. The engineer describes the work and the site, and the AI turns that into an
accurate, buildable CAD design **for that site**. The numbers come from the engineer's inputs and from
calculations, guardrails keep every design physically sound, and the engineer reviews and approves. Quantities,
estimates and DPRs come later and are out of scope here.

Written 19 Dec 2026. Replaces the prototype approach in `prototype-plan.md`, in which the AI filled template
parameters directly, often from precedent.

---

## 1. Principles

1. **The site decides the design.** Inputs come from the engineer: the brief, files, survey and answers. Nothing is
   assumed silently. A missing required input is asked for. A suggested value, whether from past data or a
   reference table, is shown as a suggestion and is used only after the engineer confirms it.
2. **Code calculates and draws. The AI interprets, asks, chooses and explains.** The AI never invents a number that
   has a formula or that should come from the engineer. It never writes CAD geometry directly: every line comes from
   tested components.
3. **Every value has a source:** stated by the engineer, read from a file, suggested and confirmed, a visible
   default convention, or calculated. The design card and the calculation sheet show the source of every value.
4. **Guardrails in three layers** (section 4). Universal checks are always on, company or state profiles are
   optional, and everything beyond them is the engineer's judgement.
5. **Two levels of design** (section 3). *Engineered* types are calculated and checked. *Drafted* designs cover
   anything else and are clearly stamped NOT ENGINEERED.
6. **Past data advises and never decides** (section 5). The library is curated, and approved designs are **not**
   added to it automatically.
7. **Repeatable.** The same inputs always give the same drawing, calculations and quantities. Every design records
   the engine version it was made with.
8. **Simple.** One Postgres database, one API, one web app and one CAD package. No queues or microservices until
   load proves they are needed.

---

## 2. How a design is made

```
Brief (text, photos, survey, PDFs)
   │
   ▼
1. Identify the design type ─────────────► engineered type, or drafted design
   │
   ▼
2. Inputs: the AI fills what the brief and files state, marks suggestions, and lists what is missing
   │   the engineer answers in the chat or completes the inputs form; suggestions need confirmation
   ▼
3. Calculations (code) ── step by step, each with formula, values, result and reference
   │
   ▼
4. Decisions ── the form of the structure (e.g. covered or open, RCC or masonry), each an explicit
   │             input with a reason, confirmed by the engineer
   ▼
5. Geometry (components) ── drawing set + quantities
   │
   ▼
6. Guardrails ── stop / warning / note, each with its reason and source
   │
   ▼
7. Engineer review ── changes create new versions; warnings need a written reason to approve
   │
   ▼
8. Approve ── DXF + PDF drawing set and the calculation sheet, stamped "for engineer's signature"
```

### Input tiers
| Tier | Meaning | Example |
|---|---|---|
| **Required** | The design cannot run without it | Drain length, catchment area, slope |
| **Suggested** | The app proposes a value with its source; it counts only once the engineer confirms it | Runoff coefficient 0.7 "dense residential (reference table)" |
| **Default** | A harmless drafting convention, always visible and editable | Size rounding step 50 mm |
| **Optional** | Refines the design when given | Outfall invert level |

Inputs can depend on each other: cover slab thickness is required only if the drain is covered.

---

## 3. Design types

### Engineered types (calculated, checked)
| Type | v1 scope | Calculated | Engineer supplies |
|---|---|---|---|
| **Storm-water drain** | Rectangular, open, covered at crossings or covered throughout; RCC, PCC or masonry walls | Design flow (rational method), size (Manning), velocity, capacity, freeboard; later section size by reach and the L-section from survey levels | Catchment, runoff, rainfall intensity, slope, space, wall system and member sizes |
| **CC / BT / paver road** | New, overlay, widening; cutoff walls, shoulders, joints | Phase 1: geometry, quantities and checks. Phase 3: pavement thickness from traffic and subgrade (IRC:58 / IRC:SP:62 for CC, IRC:37 / IRC:SP:72 for BT), from the code documents | Width, length, pavement layers until the pavement module lands |
| **Road with drain** | Road plus drains on one or both sides | Everything above, plus the road surface runoff added to the drain flow automatically | Road and drain inputs, sides |
| **Building floor plan** | One building, ground to G+2; floor plans, site plan, area statement; architectural only | Buildable envelope (plot less setbacks), areas, column grid; layout options checked for fit, access, light and air, and stairs | Plot, use, floors, room programme, wall system, setbacks |

Structural design of members (RCC walls, slabs and footings to IS 456) is a later phase. Until then, member sizes
are engineer inputs, and the design carries a note: "structural design not calculated, engineer to verify".

### Drafted designs (anything else)
- **Examples:** compound wall, sump, shed, gate, footpath detail, one-off items.
- **How it works:** the AI composes the drawing from the same components, using a structured drawing language that
  holds no raw CAD. Code checks the geometry before drawing it. Dimensions are computed from the geometry, so they
  cannot disagree with it.
- **Numbers:** they come from the engineer or from a cited precedent. There are no calculations.
- **Stamp:** "DRAFTED, NOT ENGINEERED: no structural or hydraulic check".
- **Promotion:** a drafted kind of work that SVCPE asks for repeatedly is promoted to an engineered type. It gets a
  spec, calculations and checks.

### Floor plans: the one place the AI designs space
1. **Envelope:** the plot boundary less the setbacks (from the engineer, or from an enabled profile), giving the
   maximum footprint and the floor area limits.
2. **Grid:** a structural grid, with spans chosen within the input limits.
3. **Layout options:** the AI proposes two or three room layouts on the grid, as structured data (rooms, walls,
   openings).
4. **Solver:** snaps the layout to the grid, resolves overlaps, enforces minimum clear sizes, and places doors and
   windows.
5. **Checks:** every room is reachable and has light and air, stairs line up between floors, wet areas are stacked,
   and the layout fits the envelope.
6. **Drawing:** walls with thickness, doors with swings, windows, column grid, chain dimensions, room names and
   areas, site plan with setbacks, north arrow, area statement.

---

## 4. Guardrails

| Layer | What | Default | Effect |
|---|---|---|---|
| **1. Universal** | Geometry and drawing integrity; buildability; physics for each type (drain capacity against flow, velocity range, room access, stair fit) | Always on | **Stop** for impossible or unsafe; **warning** for unusual |
| **2. Profiles** | Company, state or agency practice: "SVCPE practice" (derived from the golden set), later "Telangana municipal", a TUFIDC spec, building setbacks | **Off**; an organisation switches its own on | **Warning** that needs a written reason to depart |
| **3. Engineer** | Everything beyond: site knowledge, client and department preferences | n/a | Review and signature |

- **Stop:** the design cannot be approved. The AI explains why and proposes a fix.
- **Warning:** approval needs a written reason. Reasons are stored with the design and printed on the calculation
  sheet.
- **Note:** shown only. "Structural design not calculated" is a note.
- **Every flag gives** its id, layer, message and source. Nothing is blocked silently.
- **Thresholds** with a code basis are configurable values that show their source (for example the minimum
  self-cleansing velocity). They are confirmed against the code document before go-live.
- **Strict agency rules** belong in the estimate and DPR phases, not in design.

---

## 5. Past data

| Use | How | Status |
|---|---|---|
| Precedent for uncalculated details | Materials, joint details, finishes, the form of an element; always cited | v1 |
| Suggestions on the inputs form | "Similar past wards used C = 0.7"; confirmation required | v1 |
| Knowing what to ask | Features common to similar past projects prompt questions | v1, through the prompt |
| Reality check | A note when a design is far outside the range of similar past designs; enabled per type once there are enough similar records | Later |
| Drawing library | SVCPE DWGs and public type designs split into reusable details, mainly for drafted designs | Phase 6 |
| Testing | The golden set replayed as regression tests | v1 (already 5 SVCPE matches) |
| Learning from approvals | **Not now.** Approved designs are not added to the library. Possible later as a manual, curated "add to library" by an admin. | Deferred by decision |

**Record format v2:** site conditions (traffic, soil, catchment, space), the design, and the reasons. Search then
finds **similar sites**, not only designs that look similar. The current 26 records hold results without
conditions; the best source of conditions is SVCPE's DPRs and design calculation sheets.

**Never:** override the engineer's inputs, replace a calculation, make every design resemble the last one, or turn
another state's practice into a rule.

---

## 6. Architecture changes

```
packages/cad
  cad/inputs.py        input spec, values with source, readiness (missing / unconfirmed)
  cad/guard.py         flags, universal checks, profiles
  cad/profiles/        svcpe-practice.yaml (from today's rules.yaml), more later
  cad/calc/            hydraulics.py, sheet.py (calculation steps); pavement.py and envelope.py later
  cad/types/           engineered types: drain.py, road.py, road_with_drain.py; floor_plan.py later
  cad/templates/       geometry and quantities (today's templates, kept as the drawing components)
  cad/draw.py          drawing standard (layers, styles, title block); later loaded from SVCPE's .dwt values
services/api
  tools: get_design_spec, set_inputs, run_design, search_precedents, get_precedent
         (draft_drawing in phase 6, floor plan layout in phase 5)
  routes: design types; chat inputs (get, update, confirm); run design; approve with reasons
  db: migration 002, covering chat inputs, design type, inputs snapshot, calculations, flags, reasons, engine version, org profiles
apps/web
  design panel: Inputs (form with sources, missing, confirm) / Drawing / Calculation / Quantities / Checks
  approve: warnings need a reason; stops block
```

Removed: the path where the AI filled raw template parameters, and the raw JSON parameter editor. Engineered designs
are made only from inputs.

---

## 7. Outputs

- **Drawing set:** DXF and PDF in the drawing standard, with a title block and status stamp. Phase 1 draws the
  typical section. The drain L-section, building plans and site plans follow in their phases. True-scale sheets
  (A3/A2 with a chosen scale) come with the .dwt work.
- **Calculation sheet (PDF):** inputs and their sources, each calculation step, results, guardrail flags, and the
  engineer's reasons for any warnings.
- **Quantities:** a table per design, later exported to the estimate phase.

---

## 8. Quality and testing

| Test | What it proves |
|---|---|
| Calculation unit tests | Hand-worked examples, plus the codes' worked examples once we have the documents |
| Guardrail tests | Every check has a passing and a failing case |
| Geometry tests | DXF audit, dimensions equal geometry, layer standard, no overlaps |
| Golden replays | SVCPE cases still match their estimates |
| Agent scenarios (about 30 briefs) | It asks for missing required inputs, never invents a number, marks suggestions, labels drafted designs, and picks the right type. Run before every prompt or model change. |
| Engineer review | An SVCPE engineer checks the first designs of each type against a checklist |

---

## 9. Phases

| # | Phase | Delivers | Done when | Needs |
|---|---|---|---|---|
| 1 | **Foundation** | Inputs spec and sources, readiness, three-layer guardrails, calculation sheets, tool and prompt rework, inputs form, approval with reasons; drain hydraulics as the first calculation; roads and road with drain moved onto inputs | A drain is designed from inputs to approval with a calculation sheet; no value lacks a source | Nothing external |
| 2 | **Drain, complete** | Section size by reach, L-section and invert levels from survey levels, outfall check, survey file import | A real SVCPE drain DPR is reproduced from its inputs | A drain DPR with its survey and design sheet |
| 3 | **Roads, complete** | Pavement design module (CC and BT), overlay and widening logic, road profile from survey | Code worked examples and SVCPE road cases pass | IRC:58, IRC:SP:62, IRC:37, IRC:SP:72 documents |
| 4 | **Road with drain, complete** | Shared levels, cross-fall into the drain, kerb and inlet details | Combined SVCPE case reproduced | Phases 2 and 3 |
| 5 | **Building floor plans** | Plot and programme inputs, envelope, layout options and solver, checks, plan and site drawings, area statement | Three sample buildings of the chosen kinds drawn and checked by an engineer | Building scope decision; NBC 2016 parts; sample SVCPE building drawings |
| 6 | **Drafted designs and drawing library** | Drawing language, geometry checks, NOT ENGINEERED stamp, library from SVCPE DWGs and type designs | Ten common one-off drawings produced cleanly | SVCPE DWG archive |
| 7 | **Production go-live** | Supabase Mumbai (auth, storage, database), roles, audit, backups, monitoring, a row lock replacing the in-memory guard, hosting in India, the SVCPE drawing standard | SVCPE engineers use it on live projects | SVCPE .dwt; hosting choice; Supabase keys |
| Later | Structural design (IS 456), estimates and BOQ with agency profiles, DPR, AutoCAD plug-in, curated library additions | | | |

---

## 10. Risks

| Risk | Mitigation |
|---|---|
| Code documents not available | Thresholds stay configurable with their source; modules that need a document wait for it rather than guessing |
| Site data often missing (no soil test, no traffic count) | Suggestions with explicit confirmation, printed on the calculation sheet; never silent |
| Floor plan layouts poor or odd | The solver and checks reject bad layouts; several options; the engineer chooses; scope limited to small buildings at first |
| Liability | Every output is a draft for the engineer's signature; sources, flags and reasons are printed |
| Prompt or model changes make it worse | Agent scenario tests and golden replays before each change |
| Scope creep | Drafted designs absorb one-offs; promotion only on repeated demand |

---

## 11. Decisions needed from you or SVCPE

1. **Floor plans:** which buildings (municipal: community hall, ward office, anganwadi, toilets, shops; or
   residential), maximum floors, and whether Vastu preferences should be an option.
2. **Code documents:** IRC:58, IRC:SP:62, IRC:37, IRC:SP:72, IRC:SP:42 / IRC:SP:50, the CPHEEO storm water
   manual, NBC 2016, IS 456.
3. **An SVCPE engineer** to review the input specs, the universal checks and the SVCPE practice profile.
4. **SVCPE's .dwt** and preferred sheet sizes and scales.
5. **Hosting** for the API in India.
6. **Profiles:** whether SVCPE's organisation has the "SVCPE practice" profile switched on from day one.
