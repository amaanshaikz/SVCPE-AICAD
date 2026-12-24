"""The agent's tools. Each handler validates its own input (inputs stream eagerly, so the server does not validate
them), returns text for Claude, and may emit a UI event."""
from __future__ import annotations

import json
import uuid
from dataclasses import dataclass, field
from typing import Any

from cad import guard
from cad.inputs import InputError
from cad.types import TYPES, Infeasible, NotReady
from cad.types import run_design as run_engine

from .. import db, designs
from ..storage import storage
from ..search import search_records

TYPE_IDS = list(TYPES)
STRUCTURES = ["road", "drain", "road_with_drain"]
AI_SOURCES = ["engineer", "file", "photo", "suggested"]


def _tool(name: str, description: str, props: dict, required: list[str]) -> dict:
    return {"name": name, "description": description, "eager_input_streaming": True,
            "input_schema": {"type": "object", "properties": props, "required": required, "additionalProperties": False}}


TOOLS = [
    _tool("get_design_spec",
          "The inputs a design type needs (tier, unit, range, conditions, reference values), its universal checks, the "
          "organisation's active profile rules, and this chat's current inputs with what is missing or unconfirmed.",
          {"design_type": {"type": "string", "enum": TYPE_IDS}}, ["design_type"]),
    _tool("set_inputs",
          "Record design inputs for this chat with their source. source: 'engineer' only for values the engineer stated "
          "(in the brief or chat, including a confirmation they gave); 'file' for values taken from a file they attached "
          "(survey, PDF); 'photo' for values read from a photo or drawing image (the engineer must confirm); 'suggested' "
          "for values you propose from past designs or reference tables (the engineer must confirm). basis: where it "
          "came from. value null clears an input. Returns what is still missing or unconfirmed.",
          {"design_type": {"type": "string", "enum": TYPE_IDS},
           "values": {"type": "array", "items": {
               "type": "object", "additionalProperties": False, "required": ["id", "value", "source"],
               "properties": {"id": {"type": "string"},
                              "value": {"description": "Number, text, true/false, a list, or layers [{name, material, thickness_mm, ...}]"},
                              "source": {"type": "string", "enum": AI_SOURCES},
                              "basis": {"type": "string", "description": "e.g. 'brief', 'survey.csv', 'past design T1_cc_new', 'Chow table'"}}}}},
          ["design_type", "values"]),
    _tool("import_table_from_file",
          "Fill a table input (e.g. survey_levels, point_inflows) from a file the engineer attached in this chat (CSV, TXT "
          "or Excel), reading every row. Columns are found by their headings (chainage, R.L. / ground level, remarks...). "
          "If the file has levels at several offsets, ask the engineer which offset is the drain line and pass offset_m. "
          "Source is recorded as 'file'. Use this instead of typing rows into set_inputs.",
          {"design_type": {"type": "string", "enum": TYPE_IDS},
           "input_id": {"type": "string", "description": "The table input to fill, e.g. 'survey_levels'"},
           "filename": {"type": "string", "description": "The attached file's name as shown in the chat"},
           "offset_m": {"type": "number", "description": "Only for files with an offset column: the offset of the drain line"}},
          ["design_type", "input_id", "filename"]),
    _tool("try_layout",
          "Try a room layout for a floor_plan without saving it: the app snaps it to the grid, places doors and windows "
          "and runs the checks against this chat's other floor_plan inputs (plot, setbacks, floors, walls...). Returns "
          "the stops and warnings, the clear room sizes and the areas. Use it to work a layout out before proposing it "
          "with set_inputs (source 'suggested'). Rooms: rectangles on wall centre lines in metres, x from the plot's "
          "left boundary, y from its front (road) boundary.",
          {"rooms": {"type": "array", "items": {
              "type": "object", "additionalProperties": False, "required": ["name", "kind", "floor", "x_m", "y_m", "w_m", "d_m"],
              "properties": {"name": {"type": "string"}, "kind": {"type": "string"}, "floor": {"type": "integer"},
                             "x_m": {"type": "number"}, "y_m": {"type": "number"}, "w_m": {"type": "number"},
                             "d_m": {"type": "number"}, "door_to": {"type": "string"}}}}},
          ["rooms"]),
    _tool("run_design",
          "Run the design from this chat's inputs once nothing is missing or unconfirmed: calculations, drawing, "
          "quantities and checks, saved as a new draft version shown to the engineer as a card.",
          {"design_type": {"type": "string", "enum": TYPE_IDS},
           "title": {"type": "string", "description": "Short title, e.g. 'Storm-water drain 250 m - Ward 12, Bodhan'"},
           "rationale": {"type": "string", "description": "2-4 sentences: the choices made and why."},
           "reference_ids": {"type": "array", "items": {"type": "string"}, "description": "Ids of past designs used for suggestions."}},
          ["design_type", "title"]),
    _tool("draft_drawing",
          "Draft a drawing for work no engineered design type covers (culvert, compound wall, retaining wall, site "
          "layout, a detail), from the engineer's description and the dimensions they gave. Saved as a new version of "
          "the 'drafted' design, stamped NOT ENGINEERED (no calculations, no quantities). Units are metres; y is up. "
          "Elements: line {a,b}, polyline {points, closed, material?}, rect {x1,y1,x2,y2, material?}, circle {c,r}, "
          "arc {c,r,a1,a2 degrees ccw}, text {at, text, h?, align left/centre/right, rot?}, dim {a, b, direction "
          "horizontal/vertical, offset, text?}, leader {at, to, text}. layer: outline, hidden (dashed), centre, ground, "
          "text, dims, hatch, rebar. Materials: concrete, lean_concrete, bituminous, granular, sand, stone_chips, "
          "gravel, earth, masonry. Dimension every size the engineer gave; never invent one they did not give: leave "
          "it out and ask.",
          {"title": {"type": "string", "description": "Design title, e.g. 'Compound wall 1.8 m - Ward 4 school'"},
           "description": {"type": "string", "description": "What is drawn, in the engineer's words with their dimensions"},
           "drawing": {"type": "object", "description": "{title, heading, notes[], text_height?, entities[]}",
                       "properties": {"title": {"type": "string"}, "heading": {"type": "string"},
                                      "notes": {"type": "array", "items": {"type": "string"}},
                                      "text_height": {"type": "number"},
                                      "entities": {"type": "array", "items": {"type": "object"}}},
                       "required": ["title", "heading", "entities"]}},
          ["title", "description", "drawing"]),
    _tool("search_similar_designs",
          "Search the curated library of past designs (SVCPE Telangana projects first, then reference projects from other "
          "states). Use it for precedent on details no calculation decides, and as the basis for suggested values. "
          "Returns short summaries with ids; use get_design_record for full details.",
          {"query": {"type": "string", "description": "What you are designing, in words: structure, width, surface, context."},
           "structure": {"type": "string", "enum": STRUCTURES},
           "road_type": {"type": "string", "enum": ["cc", "bt", "paver"]},
           "limit": {"type": "integer", "minimum": 1, "maximum": 8}},
          ["query"]),
    _tool("get_design_record",
          "Full parameters, quantities and context of one past design, by the id from search_similar_designs.",
          {"id": {"type": "string"}}, ["id"]),
]


@dataclass
class ToolContext:
    org_id: uuid.UUID
    chat_id: uuid.UUID
    events: list[dict] = field(default_factory=list)   # UI events produced while running tools


class ToolInputError(ValueError):
    pass


def _need(args: Any, key: str, typ: type, optional: bool = False):
    if not isinstance(args, dict):
        raise ToolInputError("input must be an object")
    v = args.get(key)
    if v is None and optional:
        return None
    if not isinstance(v, typ):
        raise ToolInputError(f"'{key}' must be a {typ.__name__}")
    return v


def _type(args: Any) -> str:
    t = _need(args, "design_type", str)
    if t not in TYPES:
        raise ToolInputError(f"design_type must be one of {TYPE_IDS}")
    return t


def _status_text(design_type: str, st) -> str:
    spec = {i.id: i for i in TYPES[design_type].inputs}
    lines = []
    if st.missing:
        lines.append("Missing (ask the engineer, or suggest with a basis):\n" + "\n".join(
            f"  - {k}: {spec[k].label}" + (f" [{spec[k].unit}]" if spec[k].unit else "") for k in st.missing))
    if st.unconfirmed:
        lines.append("Waiting for the engineer's confirmation:\n" + "\n".join(
            f"  - {k} = {json.dumps(st.sources[k].value)} ({st.sources[k].source}: {st.sources[k].basis})" for k in st.unconfirmed))
    lines.append("READY: run_design can run now." if st.ready else "NOT READY yet.")
    return "\n".join(lines)


def _shown(design_type: str, k: str, rec: dict) -> str:
    """A stored value for the assistant: JSON for plain values, a summary for tables."""
    spec = {i.id: i for i in TYPES[design_type].inputs}.get(k)
    if spec is not None and spec.kind == "table":
        return designs.value_text(design_type, {"id": k, **rec})
    return json.dumps(rec["value"])


def _inputs_event(design_type: str, st, tool_use_id: str | None) -> dict:
    return {"type": "inputs", "tool_use_id": tool_use_id, "design_type": design_type,
            "status": {"ready": st.ready, "missing": len(st.missing), "unconfirmed": len(st.unconfirmed)}}


async def get_design_spec(ctx: ToolContext, args: dict) -> str:
    t = TYPES[_type(args)]
    profiles = await designs.org_profiles(ctx.org_id)
    checks = "\n".join(f"- [{c['level']}] {c['id']}: {c['description']} ({c['source']})" for c in guard.universal_doc(t.id))
    parts = [tid for tid in ("road_section", "rect_drain") if (tid == "road_section" and t.id != "drain") or (tid == "rect_drain" and t.id != "road")]
    prof = guard.profile_doc(profiles, parts)
    prof_text = "\n".join(f"- [{p['profile']}] {p['id']}: {p['message']} ({p['source']})" for p in prof) or "- none active"
    stored = await designs.stored_inputs(ctx.chat_id, t.id)
    st = await designs.chat_status(ctx.chat_id, t.id)
    current = "\n".join(f"  - {k} = {_shown(t.id, k, v)} ({v['source']}{'' if v.get('confirmed', True) else ', unconfirmed'})"
                        for k, v in stored.items()) or "  none yet"
    return (f"# {t.title} ({t.id}, {t.level})\n{t.description}\n\n# Inputs\n{t.spec_text()}\n\n"
            f"# Universal checks (always on)\n{checks}\n\n# Active profile rules (warnings)\n{prof_text}\n\n"
            f"# This chat's inputs\n{current}\n\n{_status_text(t.id, st)}")


async def set_inputs(ctx: ToolContext, args: dict, tool_use_id: str) -> str:
    design_type = _type(args)
    items = _need(args, "values", list)
    stored = await designs.stored_inputs(ctx.chat_id, design_type)
    saved, errors = [], []
    for it in items:
        if not isinstance(it, dict) or not isinstance(it.get("id"), str):
            errors.append("each value needs an id")
            continue
        k, src = it["id"], it.get("source")
        if src not in AI_SOURCES:
            errors.append(f"{k}: source must be one of {AI_SOURCES}")
            continue
        prev = stored.get(k)
        if prev and prev["source"] == "engineer" and src in ("photo", "suggested"):
            errors.append(f"{k}: the engineer set this to {json.dumps(prev['value'])}; change it only if they ask (source engineer)")
            continue
        if it.get("value") is None:
            stored.pop(k, None)
            saved.append(f"{k} cleared")
            continue
        try:
            new = designs.make_value(design_type, k, it["value"], src, str(it.get("basis") or ""))
            if prev and prev["source"] in ("photo", "suggested") and src == "engineer" and new["value"] == prev["value"]:
                new["basis"] = f"{prev['basis']} (confirmed by the engineer)".strip()   # keep where the suggestion came from
            stored[k] = new
            saved.append(k)
        except KeyError:
            errors.append(f"{k}: not an input of {design_type} (see get_design_spec)")
        except InputError as e:
            errors.append(str(e))
    await designs.write_inputs(ctx.org_id, ctx.chat_id, design_type, stored)
    st = await designs.chat_status(ctx.chat_id, design_type)
    ctx.events.append(_inputs_event(design_type, st, tool_use_id))
    out = [f"Saved: {', '.join(saved) or 'nothing'}."]
    if errors:
        out.append("Not saved:\n" + "\n".join(f"  - {e}" for e in errors))
    out.append(_status_text(design_type, st))
    if errors and not saved:
        raise ToolInputError("\n".join(out))
    return "\n".join(out)


async def import_table_from_file(ctx: ToolContext, args: dict, tool_use_id: str) -> str:
    design_type = _type(args)
    input_id = _need(args, "input_id", str)
    filename = _need(args, "filename", str)
    offset = args.get("offset_m")
    if offset is not None and not isinstance(offset, (int, float)):
        raise ToolInputError("'offset_m' must be a number")
    a = await db.fetch_one(
        """select * from attachment where chat_id = %s and org_id = %s and filename = %s order by created_at desc limit 1""",
        ctx.chat_id, ctx.org_id, filename)
    if not a:
        names = [r["filename"] for r in await db.fetch(
            "select filename from attachment where chat_id = %s and org_id = %s order by created_at", ctx.chat_id, ctx.org_id)]
        raise ToolInputError(f"No file named '{filename}' in this chat. Attached: {', '.join(names) or 'none'}")
    try:
        rec, note = await designs.import_table(ctx.org_id, ctx.chat_id, design_type, input_id, filename,
                                               await storage.get(a["storage_path"]),
                                               float(offset) if offset is not None else None)
    except designs.DesignError as e:
        raise ToolInputError(str(e)) from e
    st = await designs.chat_status(ctx.chat_id, design_type)
    ctx.events.append(_inputs_event(design_type, st, tool_use_id))
    rows = rec["value"]
    peek = "\n".join("  " + ", ".join(f"{k}={v}" for k, v in r.items() if v not in ("", None)) for r in rows[:3])
    return (f"Imported {input_id} from {filename}: {designs.value_text(design_type, {'id': input_id, **rec})}"
            + (f" ({note})" if note else "") + f".\nFirst rows:\n{peek}\n" + _status_text(design_type, st))


async def try_layout(ctx: ToolContext, args: dict) -> str:
    rooms = _need(args, "rooms", list)
    try:
        rec = designs.make_value("floor_plan", "rooms", rooms, "suggested", "trial")
    except InputError as e:
        raise ToolInputError(str(e)) from e
    stored = await designs.stored_inputs(ctx.chat_id, "floor_plan")
    trial = {k: {**v, "confirmed": True} for k, v in stored.items()}
    trial["rooms"] = {**rec, "confirmed": True}
    try:
        r = run_engine("floor_plan", trial)
    except NotReady as e:
        miss = [m for m in e.status.missing if m != "rooms"]
        return "Cannot try the layout yet: these floor_plan inputs are missing: " + ", ".join(miss)
    except Infeasible as e:
        return f"The layout does not work: {e.message}"
    out = []
    for f in r.flags:
        if f.level in ("stop", "warning"):
            out.append(f"{f.level.upper()} {f.id}: {f.message}")
    rows = r.results["rooms"]
    sizes = "\n".join(f"  floor {x['floor']} {x['name']} ({x['kind']}): clear {x['clear_w']:.2f} x {x['clear_d']:.2f} m "
                      f"= {x['clear_w'] * x['clear_d']:.2f} sqm" for x in rows)
    return ("Checks:\n" + ("\n".join("  " + o for o in out) if out else "  no stops or warnings") +
            f"\nAreas: built-up {r.results['total_sqm']:.1f} sqm, coverage {r.results['coverage_pct']:.1f} %, "
            f"FAR {r.results['far']:.2f}\nRooms:\n{sizes}")


async def run_design(ctx: ToolContext, args: dict, tool_use_id: str) -> str:
    design_type = _type(args)
    title = _need(args, "title", str)
    try:
        d = await designs.create(ctx.org_id, ctx.chat_id, design_type, title=title,
                                 rationale=_need(args, "rationale", str, True) or "",
                                 refs=[str(a) for a in (_need(args, "reference_ids", list, True) or [])],
                                 created_by="ai", tool_use_id=tool_use_id)
    except NotReady as e:
        return "No design created: the inputs are not complete.\n" + _status_text(design_type, e.status)
    except Infeasible as e:
        steps = "\n".join(f"  - {s.title}: {s.result}" for s in e.steps)
        return (f"No design created: the inputs admit no valid design.\n{e.message}\nCalculation so far:\n{steps}\n"
                "Explain this to the engineer and ask which input to change.")
    ctx.events.append({"type": "design", "design": designs.public(d)})
    return designs.describe(d)


async def draft_drawing(ctx: ToolContext, args: dict, tool_use_id: str) -> str:
    title = _need(args, "title", str)
    desc = _need(args, "description", str)
    drawing = _need(args, "drawing", dict)
    try:
        stored = {"description": designs.make_value("drafted", "description", desc, "drafted", "engineer's description"),
                  "drawing": designs.make_value("drafted", "drawing", drawing, "drafted", "drafted by the assistant")}
    except InputError as e:
        raise ToolInputError(f"The drawing is not valid; fix these and call again:\n{e}") from e
    await designs.write_inputs(ctx.org_id, ctx.chat_id, "drafted", stored)
    try:
        d = await designs.create(ctx.org_id, ctx.chat_id, "drafted", title=title, rationale="Drafted from the description.",
                                 refs=[], created_by="ai", tool_use_id=tool_use_id)
    except (NotReady, Infeasible) as e:
        raise ToolInputError(f"No drawing created: {getattr(e, 'message', e)}") from e
    ctx.events.append({"type": "design", "design": designs.public(d)})
    return designs.describe(d) + "\nTell the engineer it is a drafted drawing, NOT ENGINEERED: every dimension needs checking."


async def search_similar_designs(ctx: ToolContext, args: dict) -> str:
    q = _need(args, "query", str)
    structure = _need(args, "structure", str, True)
    if structure is not None and structure not in STRUCTURES:
        raise ToolInputError(f"structure must be one of {STRUCTURES}")
    limit = min(max(int(_need(args, "limit", int, True) or 5), 1), 8)
    rows = await search_records(ctx.org_id, q, structure, _need(args, "road_type", str, True), limit)
    if not rows:
        return "No matching past designs."
    return "\n".join(
        f"- id {r['id']} | {r['label']} ({r['source']}, {r['place'] or r['district'] or ''}; {r['scheme'] or r['agency'] or ''}) "
        f"| {r['structure']} | {r['summary']}" for r in rows)


async def get_design_record(ctx: ToolContext, args: dict) -> str:
    try:
        rid = uuid.UUID(_need(args, "id", str))
    except ValueError as e:
        raise ToolInputError("id is not a valid design record id") from e
    r = await db.fetch_one(
        """select r.*, p.name as project, p.place, p.district, p.agency, p.scheme, p.source, p.year
           from design_record r join project p on p.id = r.project_id where r.id = %s and r.org_id = %s""", rid, ctx.org_id)
    if not r:
        return "No design record with that id."
    q = "\n".join(f"  {x['item']}: {x['qty']} {x['unit']}" for x in r["quantities"][:30])
    return (f"{r['label']} - {r['project']} ({r['source']}; {r['place'] or ''} {r['district'] or ''}; {r['agency'] or ''} "
            f"{r['scheme'] or ''} {r['year'] or ''})\nSummary: {r['summary']}\nContext: {r['context']}\n"
            f"Section parameters: {json.dumps(r['params'], separators=(',', ':'))}\nQuantities:\n{q}")


HANDLERS = {"get_design_spec": get_design_spec, "search_similar_designs": search_similar_designs,
            "get_design_record": get_design_record, "try_layout": try_layout}
WITH_ID = {"set_inputs": set_inputs, "run_design": run_design, "import_table_from_file": import_table_from_file,
           "draft_drawing": draft_drawing}


async def run_tool(ctx: ToolContext, name: str, args: Any, tool_use_id: str) -> tuple[str, bool]:
    """Returns (result text, is_error)."""
    try:
        if name in WITH_ID:
            return await WITH_ID[name](ctx, args, tool_use_id), False
        if name in HANDLERS:
            return await HANDLERS[name](ctx, args), False
        return f"Unknown tool {name}", True
    except ToolInputError as e:
        return str(e), True
