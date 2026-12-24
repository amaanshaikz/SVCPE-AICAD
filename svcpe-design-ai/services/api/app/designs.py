"""Chat inputs, design versions made from them, and issuing drawings + the calculation sheet on approval.
Used by the agent tools and the routes."""
from __future__ import annotations

import asyncio
import datetime as dt
import re
import uuid
from typing import Any

import cad
from cad.calc.sheet import render_pdf
from cad.draw import Meta
from cad.inputs import NEEDS_CONFIRMATION, InputError, Status, Value, validate_value
from cad.inputs import value_text as text_of
from cad.survey import ParseError, file_text, parse_table
from cad.types import TYPES, get_type, run_design, status

from . import audit, db
from .storage import storage

MIME = {"dxf": "image/vnd.dxf", "pdf": "application/pdf", "svg": "image/svg+xml", "calc": "application/pdf"}
EXT = {"dxf": "dxf", "pdf": "pdf", "svg": "svg", "calc": "pdf"}


class DesignError(Exception):
    pass


# ---- inputs ------------------------------------------------------------------------------------------------------

async def stored_inputs(chat_id: uuid.UUID, design_type: str) -> dict[str, dict]:
    row = await db.fetch_one("select inputs from chat_input where chat_id = %s and design_type = %s", chat_id, design_type)
    return row["inputs"] if row else {}


async def write_inputs(org_id: uuid.UUID, chat_id: uuid.UUID, design_type: str, inputs: dict[str, dict]) -> None:
    await db.execute(
        """insert into chat_input (chat_id, org_id, design_type, inputs) values (%s, %s, %s, %s)
           on conflict (chat_id, design_type) do update set inputs = excluded.inputs, updated_at = now()""",
        chat_id, org_id, design_type, db.J(inputs))


def make_value(design_type: str, input_id: str, value: Any, source: str, basis: str = "") -> dict:
    """Validate one value against the spec. Raises KeyError (unknown input) or cad.inputs.InputError."""
    spec = {i.id: i for i in get_type(design_type).inputs}
    if input_id not in spec:
        raise KeyError(input_id)
    v = validate_value(spec[input_id], value)
    return Value(value=v, source=source, basis=basis[:200], confirmed=source not in NEEDS_CONFIRMATION).model_dump()


async def import_table(org_id: uuid.UUID, chat_id: uuid.UUID, design_type: str, input_id: str, filename: str,
                       data: bytes, offset_m: float | None = None) -> tuple[dict, str]:
    """Fill a table input (survey levels, inflows) from a CSV / TXT / Excel file, source 'file'. Returns (record, note).
    Raises DesignError with a message for the engineer or the assistant."""
    spec = {i.id: i for i in get_type(design_type).inputs}
    inp = spec.get(input_id)
    if inp is None or inp.kind != "table":
        tables = [i.id for i in spec.values() if i.kind == "table"]
        raise DesignError(f"'{input_id}' is not a table input of {design_type}; table inputs: {', '.join(tables) or 'none'}")
    try:
        rows, note = parse_table(await asyncio.to_thread(file_text, filename, data), [c.model_dump() for c in inp.columns], offset_m)
        rec = make_value(design_type, input_id, rows, "file", f"imported from {filename}" + (f", {note}" if note else ""))
    except (ParseError, InputError) as e:
        raise DesignError(f"{filename}: {e}") from e
    stored = await stored_inputs(chat_id, design_type)
    stored[input_id] = rec
    await write_inputs(org_id, chat_id, design_type, stored)
    return rec, note


async def chat_status(chat_id: uuid.UUID, design_type: str) -> Status:
    return status(design_type, await stored_inputs(chat_id, design_type))


async def form(chat_id: uuid.UUID, design_type: str) -> dict:
    """The inputs form for the web app: spec, which inputs apply, values with sources, readiness."""
    t = get_type(design_type)
    stored = await stored_inputs(chat_id, design_type)
    st = status(design_type, stored)
    items = []
    for i in t.inputs:
        rec = stored.get(i.id) or (st.sources[i.id].model_dump() if i.id in st.sources else None)
        items.append({**i.model_dump(exclude={"when"}), "active": i.id in st.active, "record": rec})
    return {"design_type": design_type, "title": t.title, "level": t.level, "inputs": items,
            "missing": st.missing, "unconfirmed": st.unconfirmed, "ready": st.ready}


async def chat_inputs_summary(chat_id: uuid.UUID) -> list[dict]:
    out = []
    for r in await db.fetch("select design_type, inputs from chat_input where chat_id = %s order by updated_at", chat_id):
        if r["design_type"] not in TYPES:
            continue
        st = status(r["design_type"], r["inputs"])
        out.append({"design_type": r["design_type"], "title": TYPES[r["design_type"]].title, "ready": st.ready,
                    "missing": len(st.missing), "unconfirmed": len(st.unconfirmed)})
    return out


async def org_profiles(org_id: uuid.UUID) -> list[str]:
    row = await db.fetch_one("select settings from org where id = %s", org_id)
    return list((row or {}).get("settings", {}).get("profiles", []))


# ---- designs -----------------------------------------------------------------------------------------------------

async def create(org_id: uuid.UUID, chat_id: uuid.UUID, design_type: str, *, title: str, rationale: str = "",
                 refs: list[str] | None = None, created_by: str = "ai", tool_use_id: str | None = None) -> dict:
    """Run the design from the chat's inputs and store a draft version.
    Raises cad.types.NotReady (inputs missing / unconfirmed) or cad.types.Infeasible (no valid design)."""
    stored = await stored_inputs(chat_id, design_type)
    res = run_design(design_type, stored, profiles=await org_profiles(org_id))
    meta = Meta(project=title, **({"status": "DRAFTED - NOT ENGINEERED"} if res.level == "drafted" else {}))
    rendered = await asyncio.to_thread(cad.render_set, res.template_id, res.params, meta, ("svg",))
    row = await db.fetch_one(
        """insert into design (org_id, chat_id, version, design_type, level, template_id, title, params, summary, rationale,
                               assumptions, refs, checks, quantities, inputs, calc, results, results_table, flags,
                               engine_version, created_by, tool_use_id)
           values (%s, %s, coalesce((select max(version) from design where chat_id = %s), 0) + 1,
                   %s, %s, %s, %s, %s, %s, %s, '[]'::jsonb, %s, '[]'::jsonb, %s, %s, %s, %s, %s, %s, %s, %s, %s)
           returning *""",
        org_id, chat_id, chat_id, design_type, res.level, res.template_id, title, db.J(res.params), res.summary, rationale,
        db.J(refs or []), db.J([q.model_dump() for q in res.quantities]), db.J([i.model_dump() for i in res.inputs]),
        db.J([s.model_dump() for s in res.steps]), db.J(res.results), db.J([list(x) for x in res.table]),
        db.J([f.model_dump() for f in res.flags]), res.engine_version, created_by, tool_use_id)
    sheets = []
    for n, sh in enumerate(rendered["sheets"], 1):
        path = f"{org_id}/designs/{row['id']}/preview{'' if n == 1 else f'-{n}'}.svg"
        await storage.put(path, sh["svg"], MIME["svg"])
        sheets.append({"title": sh["title"], "preview_path": path})
    await db.execute("update design set preview_path = %s, sheets = %s where id = %s",
                     sheets[0]["preview_path"], db.J(sheets), row["id"])
    await db.execute("update chat set updated_at = now() where id = %s", chat_id)
    row["preview_path"], row["sheets"] = sheets[0]["preview_path"], sheets
    if created_by == "ai":     # the engineer's own runs are recorded by the route, with their user id
        await audit.record(org_id, None, "design.run", "design", row["id"], version=row["version"], design_type=design_type,
                           by="assistant", chat_id=str(chat_id))
    return row


def counts(flags: list[dict]) -> dict:
    return {lvl: sum(1 for f in flags if f["level"] == lvl) for lvl in ("stop", "warning", "note")}


def public(d: dict) -> dict:
    """What the web app gets for a design."""
    keys = ("id", "chat_id", "version", "design_type", "level", "template_id", "title", "summary", "rationale", "refs",
            "quantities", "inputs", "calc", "results_table", "flags", "reasons", "status", "created_by", "approved_at",
            "created_at", "tool_use_id", "engine_version")
    out = {k: d.get(k) for k in keys}
    out["type_title"] = TYPES[d["design_type"]].title if d["design_type"] in TYPES else d["design_type"]
    out["counts"] = counts(d["flags"])
    out["sheets"] = [s["title"] for s in (d.get("sheets") or [])] or ["Drawing"]
    out["inputs"] = [{**i, "text": value_text(d["design_type"], i)} for i in (d.get("inputs") or [])]
    return out


def describe(d: dict) -> str:
    """Tool result text for Claude."""
    c = counts(d["flags"])
    head = f"Design v{d['version']} saved as a draft card for the engineer (id {d['id']})."
    if c["stop"]:
        head += " It has STOPS, so it cannot be approved: change the inputs (set_inputs) and run the design again."
    if c["warning"]:
        head += " Each warning needs the engineer's written reason before approval."
    res = "\n".join(f"  {k}: {v}" for k, v in d["results_table"]) or "  (no calculations)"
    flags = "\n".join(f"  [{f['level']}] {f['message']} ({f['layer']}{', ' + f['profile'] if f.get('profile') else ''}; "
                      f"{f['source']})" for f in d["flags"]) or "  none"
    qty = "\n".join(f"  {q['item']}: {q['qty']} {q['unit']}" for q in d["quantities"])
    return f"{head}\nSummary: {d['summary']}\nResults:\n{res}\nChecks:\n{flags}\nQuantities:\n{qty}"


async def get(org_id: uuid.UUID, design_id: uuid.UUID) -> dict | None:
    return await db.fetch_one("select * from design where id = %s and org_id = %s", design_id, org_id)


def _slug(s: str) -> str:
    return re.sub(r"[^A-Za-z0-9]+", "_", s).strip("_")[:60] or "design"


def value_text(design_type: str, rec: dict) -> str:
    t = TYPES.get(design_type)
    spec = {i.id: i for i in t.inputs} if t else {}
    return text_of(spec.get(rec.get("id", "")), rec["value"])


async def approve(org_id: uuid.UUID, user_id: uuid.UUID, user_name: str, d: dict, project: str | None,
                  reasons: dict[str, str]) -> list[dict]:
    """Issue DXF, PDF and SVG drawings and the calculation sheet for a version. Stops block; every warning needs a reason."""
    if d["status"] == "approved":
        return await db.fetch("select * from generated_file where design_id = %s order by kind", d["id"])
    if d["status"] == "superseded":
        raise DesignError("This version was superseded by a later approval.")
    stops = [f for f in d["flags"] if f["level"] == "stop"]
    if stops:
        raise DesignError("This version has stops and cannot be approved: " + "; ".join(f["message"] for f in stops))
    reasons = {k: v.strip() for k, v in (reasons or {}).items() if v and v.strip()}
    missing = [f for f in d["flags"] if f["level"] == "warning" and f["id"] not in reasons]
    if missing:
        raise DesignError("Give a reason for each warning before approving: " + "; ".join(f["message"] for f in missing))
    today = dt.date.today().strftime("%d/%m/%Y")
    drafted = d["level"] == "drafted"
    status_text = ("DRAFTED - NOT ENGINEERED - CHECK BEFORE USE" if drafted
                   else "APPROVED FOR ISSUE - SUBJECT TO ENGINEER'S SIGNATURE")
    notes = (["Design inputs, calculations and checks: see the calculation sheet issued with this drawing."]
             if d["inputs"] and not drafted else [])
    meta = Meta(project=project or d["title"], drawing_no=f"{d['version']:02d}", status=status_text, approved_by="",
                date=today, notes=notes)
    rendered = await asyncio.to_thread(cad.render_set, d["template_id"], d["params"], meta, ("dxf", "pdf", "svg"))
    base = f"{_slug(d['title'])}_v{d['version']}"
    many = len(rendered["sheets"]) > 1
    files: list[tuple[str, str, bytes]] = []          # (kind, filename, data)
    for n, sh in enumerate(rendered["sheets"], 1):
        stem = f"{base}_{n}_{_slug(sh['title']).lower()}" if many else base
        files += [("dxf", f"{stem}.dxf", sh["dxf"]), ("svg", f"{stem}.svg", sh["svg"])]
    files.append(("pdf", f"{base}.pdf", rendered["pdf"]))
    if d["inputs"] and not drafted:
        t = TYPES.get(d["design_type"])
        calc = await asyncio.to_thread(
            render_pdf, title=project or d["title"], type_title=t.title if t else d["design_type"], version=d["version"],
            status="APPROVED - SUBJECT TO ENGINEER'S SIGNATURE", engine_version=d["engine_version"] or "", date=today,
            inputs=[{**i, "value": value_text(d["design_type"], i)} for i in d["inputs"]], steps=d["calc"],
            results=[tuple(x) for x in d["results_table"]], flags=d["flags"], reasons=reasons, quantities=d["quantities"],
            approved_by=user_name)
        files.append(("calc", f"{base}_calculations.pdf", calc))
    out = []
    for kind, name, data in files:
        path = f"{org_id}/designs/{d['id']}/{name}"
        await storage.put(path, data, MIME[kind])
        out.append(await db.fetch_one(
            """insert into generated_file (org_id, chat_id, design_id, kind, filename, storage_path, size, created_by)
               values (%s, %s, %s, %s, %s, %s, %s, %s) returning *""",
            org_id, d["chat_id"], d["id"], kind, name, path, len(data), user_id))
    await db.execute("update design set status = 'superseded' where chat_id = %s and status = 'approved'", d["chat_id"])
    await db.execute("update design set status = 'approved', approved_by = %s, approved_at = now(), reasons = %s where id = %s",
                     user_id, db.J(reasons), d["id"])
    return out
