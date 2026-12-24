# Prototype Plan: AI Design Assistant (CC Road + Drain) with AutoCAD Output

## 0. Decisions locked
| Topic | Decision |
|---|---|
| Scope v1 | **CC road + CC/RCC drain** (and the combined road-with-side-drain) |
| CAD | **Server generates DXF/DWG/PDF now**; **AutoCAD .NET plug-in later**, reading the same design data |
| Users | **Hosted web app**, logins for a small engineering team |
| Inputs | **Text, site photos/sketches, survey files, map location** |
| Data | Client shares a **marked sample (50–80 projects)** first, full archive later |
| Stack | **Next.js** frontend + **Python FastAPI** backend |
| Hosting | **Cloud, India region**, using your **existing Supabase** (Postgres + pgvector + Auth + Storage) |
| AI | **Claude API**: `claude-opus-5-5` for the chat agent, `claude-haiku-5-5` (Batch API) for bulk file reading |

Core rule: **the AI chooses and explains; code calculates and draws; the engineer approves.**

---

## 1. Architecture

```
 ┌───────────────────────── Next.js (Vercel or container, India region) ─────────────────────────┐
 │  Sidebar: New chat · Chats · Library     │   Chat (streaming)        │   File panel          │
 │                                          │   attachments, map pin    │   DXF viewer, PDF,    │
 │                                          │   design cards + Approve  │   params, quantities  │
 └──────────────────────────────────┬─────────────────────────────────────────────────────────────┘
                                    │ HTTPS + SSE (streaming)          Supabase Auth (JWT)
 ┌──────────────────────────────────▼──────────────────── FastAPI (container, Mumbai) ───────────┐
 │  Chat API ── Agent loop (Claude Messages API, tools) ──┬── Retrieval (SQL + pgvector)          │
 │                                                        ├── Rules engine (design rules)         │
 │                                                        ├── CAD engine (templates → ezdxf)      │
 │                                                        ├── Quantity engine                     │
 │                                                        └── Input readers (photos, survey, map) │
 └───────────────┬───────────────────────────────────────────────┬──────────────────────────────┘
                 │                                               │
 ┌───────────────▼────────────── Supabase (ap-south-1) ──┐   ┌────▼──────── Worker(s) ─────────────┐
 │ Postgres + pgvector  │ Storage buckets │ Auth │ Queue │◄──┤ Ingestion pipeline (archive files)  │
 └───────────────────────────────────────────────────────┘   │ DWG→DXF, Excel, PDF, Haiku batch    │
                                                             └─────────────────────────────────────┘
 Phase 2: AutoCAD .NET plug-in ──(fetch design JSON via API)──► draws natively in the engineer's AutoCAD
```

Four deployable pieces: **web**, **api**, **worker**, **Supabase**. All but Supabase are containers, so they can later move to the client's own server unchanged.

---

## 2. Frontend (Claude-like)

**Layout**
- **Left sidebar:** New chat · search · list of chats (grouped by date, renamable) · **Library** · user menu.
- **Library page:** every generated file across all chats (DXF, DWG, PDF, PNG, quantity sheets), filterable by project, structure type, date and user. Clicking a file opens it in the panel; each file links back to the chat that made it.
- **Chat:** streaming replies, a visible "researching past projects..." step, file attachments (photos, survey CSV/XLSX/DWG), and a **map picker** (MapLibre + OpenStreetMap; drop a pin or paste a Google Maps link).
- **File panel:** opens beside the chat (right side as in Claude, with an option to dock it left). Tabs inside it:
  - **Drawing:** in-browser DXF viewer (`dxf-viewer`, three.js) with zoom, pan and layers.
  - **Parameters:** editable table of the design values (width, thicknesses, drain size...). Editing re-runs the template.
  - **Quantities:** measurement sheet (item, L×B×D, qty), downloadable as Excel.
  - **References:** the past projects used as inspiration, with thumbnails and why each was picked.
  - **Download:** DWG / DXF / PDF.
- **Design card in chat:** a summary of the proposed parameters, the similar past projects and the rule checks, with buttons **Approve & draw · Edit · Ask why**.

**Tech:** Next.js (App Router) + TypeScript, Tailwind + shadcn/ui, Supabase JS for auth, SSE for streaming, `dxf-viewer`, `react-pdf`, MapLibre GL.

---

## 3. Backend (FastAPI)

### 3.1 Agent: Claude Messages API with our own tool loop
We host the loop (rather than Managed Agents) because the tools touch our DB and CAD engine, and **drawing needs an engineer's approval** in the UI.
- Model `claude-opus-5-5`, adaptive thinking, `effort: high` for design turns, streaming, `fallbacks: "default"` for refusals.
- **Prompt caching** on the system prompt, firm conventions and tool definitions (stable prefix).
- Images (site photos and sketches) go to Claude as image blocks; large reused files go through the **Files API**.
- Every message, tool call and result is stored in Postgres, so chats reload and can be audited.

### 3.2 Agent tools
| Tool | Does | Engine |
|---|---|---|
| `read_site_inputs` | Summarises the text, photos and sketches into a structured **site profile** (terrain, built-up, existing surface, drainage, constraints) | Claude vision |
| `locate_site` | Map pin → district/town, and (later) soil, rainfall zone | Geocoder + lookup tables |
| `parse_survey` | Survey CSV/XLSX/DWG → chainage, ground levels, offsets | Python |
| `search_similar_designs` | Site profile + structure → top-k past design records (vector search + SQL filters) | pgvector |
| `get_design_record` | Exact parameters, quantities and thumbnail of one past project | SQL |
| `get_design_rules` | Rules for the structure (thickness by soil/traffic, drain size by catchment, minimums) | Rules engine |
| `propose_design` | Template + parameters → validates against the rules → returns the draft with checks passed/failed | Templates + rules |
| `compute_quantities` | Design → measurement rows; with survey data, chainage-wise earthwork | Quantity engine |
| `generate_drawing` | **Runs only after the user approves.** Design → DXF + DWG + PDF + PNG → Storage → Library | CAD engine |

### 3.3 Typical conversation flow
1. User: "4 m CC road with a drain on one side, 650 m, colony in Kosgi, black cotton soil", plus photos, a survey file and a map pin.
2. The agent reads the inputs, builds the site profile and confirms anything missing (e.g. "Drain on which side? Where is the outfall?").
3. It searches past projects and shows 3–5 similar ones with reasons.
4. It proposes parameters (e.g. GSB 150, PCC 75, CC M30 150; drain 0.45×0.45, walls 0.23), shows the rule checks, and explains each difference from the past projects.
5. The engineer edits or approves → `generate_drawing` → files appear in the panel and the Library.
6. Follow-ups ("make it 3.5 m", "add a cover slab") produce a **new version** of the design; old versions stay in the Library.

---

## 4. CAD engine (parametric templates)
- Each structure is a Python **template class** with:
  - a parameter schema (pydantic: types, units, allowed ranges);
  - `validate()`, which runs the rules;
  - `draw(doc)`, which uses ezdxf;
  - `quantities()`.
- v1 templates: **CCRoad**, **RectDrain** (open / with cover slab, CC or RCC), **RoadWithSideDrain** (combined).
- Sheets produced:
  1. Typical cross-section (dimensioned, layer callouts).
  2. Drain structural detail (with reinforcement if RCC).
  3. **Chainage-wise cross-sections and L-section**, when a survey file is given.
  4. Plan / key plan, when an alignment is given.
  5. Title block.
- **Firm look:** import the client's `.dwt`, layer standard, blocks, title block, text and dimension styles once, so the output looks like their own drawings.
- Formats:
  - **DXF** (ezdxf).
  - **DWG** (ODA File Converter on the server; check its licence terms for commercial use).
  - **PDF/PNG** (ezdxf drawing add-on).
- **Phase 2 plug-in:** a C# AutoCAD .NET plug-in calls `GET /designs/{id}` and redraws the same parameters natively. One design JSON feeds both outputs.

---

## 5. Data layer (Supabase)

### 5.1 Storage buckets
`archive-raw` (client files, private) · `attachments` (chat uploads) · `generated` (outputs) · `thumbnails`

### 5.2 Tables (every table has `org_id`, so multi-tenant later is easy)
| Table | Key columns |
|---|---|
| `project` | name_of_work, agency, place, district, lat/lng, year, work_type, length, budget |
| `site_context` | project_id, terrain, soil, traffic, row_width, urban_rural, outfall, source (doc / engineer / inferred), confidence |
| `file_index` | path, sha256, kind, project_id, summary, **embedding**, parse_status, parser_version |
| `design_record` | project_id, structure_type, template_id, **params (jsonb)**, description, **embedding**, source_file, thumbnail, review_status |
| `estimate_measure` | project_id, item_text, nos, L, B, D, qty, unit (light, from the estimate Excel) |
| `quantity_row` | design_id, item, L, B, D, qty, unit |
| `design_rule` | structure_type, rule_key, condition, value, source (IRC / G.O. / firm), reviewed_by |
| `chat`, `message`, `tool_call` | conversation history and audit trail |
| `design` (new) | chat_id, template_id, params, version, status (draft / approved), checks |
| `generated_file` | design_id, kind (dxf/dwg/pdf/png/xlsx), storage_path, created_by |

- **Indexes:** HNSW on embeddings; btree on structure_type, agency, year, district.
- **Row-level security** on all tables, so users only see their organisation's data.

### 5.3 Embeddings
Claude has no embeddings endpoint. Options:
- **Voyage AI** (Anthropic's recommended partner; best quality). Needs a data agreement, since descriptions leave our system.
- A **self-hosted open model** (e.g. bge-m3) in the worker, so nothing leaves.

Only short **descriptions** are embedded ("4 m CC road, colony lane, black cotton soil, GSB 150..."), never whole files.

---

## 6. Ingestion pipeline (worker)
```
upload marked sample → file_index (hash, dedupe) → classify (rules + Haiku)
  → DWG: ODA → DXF → ezdxf: layers, text, dims, title block → map to template params
  → PDF/scan drawings: render pages → Haiku/Opus vision → params
  → Excel estimate: openpyxl → header + measurement rows
  → cross-check drawing vs estimate → flag mismatches
  → site_context (DPR text + marking sheet + engineer)
  → description → embedding → design_record (review_status = pending)
  → review screen → engineer approves / fixes → status = approved
```
- Jobs go into a **Postgres queue** (Supabase Queues / pgmq), so no Redis is needed. They're idempotent by file hash, and each record stores its parser version.
- Bulk AI reading uses the **Batch API with `claude-haiku-5-5`** (cheap, async). Hard pages escalate to Opus.
- A **review screen** (admin) shows the drawing thumbnail next to the extracted parameters, with approve/fix. Only *approved* records are used for search.
- **Rules** come from the downloaded references (IRC:SP:42, IRC:86, the TNRD roads handbook, PMGSY) plus the firm's habits. A senior engineer reviews them before they go live.

---

## 7. Quality check (built in from day 1)
- **Golden set:** 15–20 approved past projects. Give the AI only their inputs (place, width, length, soil, photos) and compare its proposed parameters with what the firm actually designed.
- **Targets:** right template ≥ 95%; key parameters (width, layer thicknesses, drain size) match or are justified ≥ 85%; zero rule violations in approved drawings.
- Re-run on every change to prompts, rules or templates.

---

## 8. Scalability path
| Grows | How |
|---|---|
| More structure types (BT road, culverts, SWD, sheds, toilets) | Add a template class + rules + ingest those records. No change to the chat or the DB shape |
| More users | Stateless API containers scale horizontally; Supabase plan upgrade |
| Full archive (thousands of files) | More workers; light index for all, deep parse by priority or on demand |
| Estimation (phase 2) | Add SoR, rate and abstract tables; `price_items`, `build_abstract` and `export_estimate` tools; same chat |
| Live AutoCAD | .NET plug-in reads the same design API |
| Other firms (product) | `org_id` + RLS already in place |
| Privacy-sensitive clients | Containers move on-prem; Supabase can be self-hosted |

---

## 9. Repo layout
```
apps/web/            Next.js UI
services/api/        FastAPI: chat, agent, tools, auth middleware
services/worker/     ingestion jobs
packages/cad/        templates, rules, quantity engine, ezdxf drawing (shared by api + worker)
packages/db/         SQL migrations (Supabase), seed rules
data/reference/      public codes and guidelines (downloaded)
eval/golden/         golden-set cases + runner
```

---

## 10. Milestones (1–2 developers)
| # | Weeks | Delivers |
|---|---|---|
| M0 | 1 | Repo, Supabase schema + RLS + buckets, auth, deploy skeleton (web + api + worker) |
| M1 | 2–3 | **CAD engine**: CCRoad, RectDrain and RoadWithSideDrain templates in the firm's style; DXF/DWG/PDF output; quantities |
| M2 | 2–3 | **Ingestion** of the marked sample → design records → review screen → rules file |
| M3 | 2–3 | **Chat agent + Claude-like UI**: sidebar, chats, Library, file panel, design card, approval |
| M4 | 2 | Survey parsing → chainage sections and earthwork; map; golden-set eval; pilot with 2–3 engineers |

Roughly **9–12 weeks** to a pilot. M1 and M2 can run in parallel.

---

## 11. Risks and mitigations
| Risk | Mitigation |
|---|---|
| Client DWGs are "dumb" (exploded lines) | Test 10–20 files in week 1; fall back to vision + estimate dimensions + manual tagging |
| Site context missing in old projects | Marking sheet columns + engineer review; the AI asks the user for missing context on new jobs |
| Survey formats vary | Support 2–3 common formats first; a mapping screen for others |
| Hallucinated values | Values only come from records, rules or user input; templates validate ranges; the engineer approves before drawing |
| ODA converter licensing | Confirm terms; DXF works in AutoCAD regardless |
| Data privacy | Supabase Mumbai, RLS, private buckets, Claude API with zero data retention requested for the org, self-hosted embeddings if required |

---

## 12. Needed before build starts
1. **Supabase project region.** Is it Mumbai (ap-south-1)? If not, create a new project there.
2. **Anthropic API account** (Console), with zero data retention requested if the client needs it.
3. From the client: **the marked sample** (see [data-manifest.md](data-manifest.md)), **their .dwt template, layers and blocks**, and **2–3 sample survey files**.
4. Embeddings choice: **Voyage** (quality) or **self-hosted** (privacy).
5. A senior estimator/engineer for about 2 hours a week to approve records and rules.
