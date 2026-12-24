# SVCPE Design AI

A chat app in which SVCPE engineers describe a work (text, photos, sketches, PDFs, survey and level files) and get a
design made from the site's own values: calculations, drawings, quantities and checks. Engineered types: drains
(uniform slope, or by reaches from survey levels), roads (typical section, or from survey levels with finished
levels and cut/fill; design traffic and subgrade modulus), roads with side drains (on one levels survey, with kerbs
and inlets) and building floor plans. Other work can be drafted as a drawing stamped NOT ENGINEERED. Designs are
drafts until the engineer approves one; approval issues the drawing as DXF (opens in AutoCAD), PDF and SVG plus a
calculation sheet (PDF), and files them in the Library. See `../production-plan.md` for the full plan.

```
apps/web            Next.js web app: sidebar, chat, inputs panel, design panel
services/api        FastAPI: chats, streaming Claude agent, inputs, designs, uploads, library, auth, storage
packages/cad        Python CAD engine, no AI in here:
  cad/types/          design types: input spec, calculations, universal checks
                      (drain, road, road_with_drain, floor_plan, drafted)
  cad/inputs.py       input tiers, value sources, readiness
  cad/guard.py        guardrails: universal checks + optional profiles (cad/profiles/*.yaml)
  cad/calc/           hydraulics (rational method, Manning), drain reaches from levels (profile.py), road
                      finished levels and earthwork (road_profile.py), pavement traffic (pavement.py), floor plan
                      layout (plan.py), and the calculation sheet PDF
  cad/templates/      drawing templates: parameters -> geometry, quantities, DXF/PDF/SVG (one or more sheets)
  cad/lsection.py     longitudinal sections (shared by drains and roads)
  cad/drafting.py     drawing language for drafted (not engineered) drawings, with geometry checks
db/migrations       Postgres schema (same SQL for local Docker and Supabase)
eval                Golden-set cases and the template fit check
scripts             ingest_golden.py: loads the golden set into the design library
```

## How it works

1. The engineer writes a brief. Claude identifies the design type, reads its input spec (`get_design_spec`) and
   records every value the brief and attachments give (`set_inputs`), each with its source: engineer, file, photo
   or suggested.
2. Missing inputs are asked for, not assumed. Claude may suggest a value from reference tables or past designs, but
   a suggestion (or a value read from a photo) counts only once the engineer confirms it, in the chat or in the
   Inputs panel.
3. When every input is in place, the design runs (`run_design`, or **Run design** in the Inputs panel): the engine
   calculates (e.g. drain flow by the rational method and size by Manning), builds the drawing from a tested
   template, computes quantities and runs the checks. Each run is a new version.
4. **Guardrails**, in three layers:
   - Universal checks, always on: a **stop** blocks approval (e.g. the drain does not carry the flow, a CC road
     with no concrete top); a **warning** needs the engineer's written reason to approve; a **note** states scope
     (e.g. structural design not calculated).
   - Profiles: optional company or state practice (`cad/profiles/svcpe-practice.yaml`), warnings only, off unless
     the organisation turns them on (`org.settings.profiles`). Rules stay `reviewed: false` until an SVCPE engineer
     confirms them.
   - The engineer's judgement for everything else.
5. **Approve & issue drawings** renders DXF + PDF + SVG and the calculation sheet (inputs with sources,
   calculations, results, checks with reasons, quantities).

Past designs advise: precedent for details no calculation settles, and the basis for suggested values. Approved
designs are not added to the library automatically.

The AI never draws or calculates: the same inputs always give the same design.

## Run it locally

Needs Python 3.12, Node 20+, Docker.

```bash
docker compose up -d
```

```bash
python3.12 -m venv .venv && .venv/bin/pip install -r services/api/requirements.txt pytest
```

```bash
.venv/bin/python scripts/ingest_golden.py ../golden
```

Claude credentials (once per machine): `ant auth login`, or put `ANTHROPIC_API_KEY=...` in `.env`.

```bash
cd services/api && ../../.venv/bin/uvicorn app.main:app --port 8000 --reload
```

```bash
npm --prefix apps/web install && npm --prefix apps/web run dev
```

Open http://localhost:3000. With `AUTH_MODE=dev` there is no login (one local user, an admin).

Database changes: run each new file in `db/migrations/` once, in order (the Docker database runs them only when it
is first created), e.g. `docker exec -i svcpe-design-ai-db-1 psql -U svcpe svcpe < db/migrations/004_production.sql`.

## Tests

```bash
.venv/bin/python -m pytest -q packages/cad/tests
```

They check that the templates reproduce SVCPE's own estimate quantities (Shadnagar UIDF roads, Bodhan TUFIDC
drain), that every Odisha golden project fits a template and draws, the hydraulics against hand calculations,
input readiness and sources, drain sizing (including infeasible sites), road runoff added to side drains, the
universal checks and profiles, and the calculation sheet.

```bash
.venv/bin/python eval/template_fit.py ../golden
```

Re-checks the golden projects and compares template quantities with each project's estimate.

## Go live

See [docs/DEPLOY.md](docs/DEPLOY.md): Supabase in Mumbai (ap-south-1), hosting in India, roles, backups and
monitoring. Client files are confidential: the database and storage stay in the Mumbai project; drawings and
uploads go to the Claude API only as part of a chat.

## Roles and audit

viewer (reads the library and issued files), engineer (designs and approves), admin (also manages roles and reads
the audit log at `/api/admin/audit`). Every chat change, input change, design run, approval, upload and download is
recorded in `audit_log`.

## Scaling notes

- The API is stateless: one assistant reply per chat is held as a lease row (`chat_run`) in Postgres, so several
  API containers can run behind a load balancer.
- Rendering runs in a thread inside the API. If drawings get large, move `designs.approve` to a worker; the `cad`
  package is already separate for that.
- Profiles can carry data tables as well as rules: `pavement_catalogue` (rows: road_type, traffic_max (msa for BT,
  million commercial vehicles for CC), cbr_min, min_total_mm, min_surface_mm, source) and `room_minimums` (kind, min_area_sqm, min_width_m,
  source), loaded from the IRC / building-rule documents. None is built in.
- New structures (culverts, footpaths, retaining walls) are a drawing template in `packages/cad/cad/templates/` plus
  a design type in `packages/cad/cad/types/` (inputs, calculations, universal checks) and tests; the agent and the
  Inputs panel pick them up from the catalog automatically.
- Embeddings: Voyage now (`app/search.py: embed`); swapping to self-hosted bge-m3 only changes that function.
