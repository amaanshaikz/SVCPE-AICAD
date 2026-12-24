"""HTTP API for the web app. All routes are under /api and scoped to the caller's organisation."""
from __future__ import annotations

import json
import logging
import mimetypes
import time
import uuid
from contextlib import asynccontextmanager
from typing import Literal

from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response, StreamingResponse
from pydantic import BaseModel, Field

from cad.inputs import InputError
from cad.types import TYPES, Infeasible, NotReady, catalog

from cad.types import ENGINE_VERSION

from . import audit, db, designs, runlock
from .agent import loop
from .auth import User, admin_user, current_user, engineer_user
from .config import settings
from .storage import storage


@asynccontextmanager
async def lifespan(app: FastAPI):
    await db.pool.open(wait=True)
    yield
    await db.pool.close()


app = FastAPI(title="SVCPE Design AI", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins, allow_methods=["*"], allow_headers=["*"])
log = logging.getLogger("svcpe.api")
STARTED = time.time()


@app.middleware("http")
async def access_log(request: Request, call_next):
    """One line per request: method, path, status, time. No bodies, no query strings (they may hold names)."""
    t = time.perf_counter()
    try:
        resp = await call_next(request)
    except Exception:
        log.exception("%s %s failed", request.method, request.url.path)
        raise
    ms = (time.perf_counter() - t) * 1000
    (log.warning if resp.status_code >= 500 else log.info)("%s %s %s %.0fms", request.method, request.url.path, resp.status_code, ms)
    return resp


async def _chat(user: User, chat_id: uuid.UUID) -> dict:
    c = await db.fetch_one("select * from chat where id = %s and org_id = %s and user_id = %s", chat_id, user.org_id, user.id)
    if not c:
        raise HTTPException(404, "Chat not found")
    return c


def _file(f: dict) -> dict:
    return {k: f[k] for k in ("id", "chat_id", "design_id", "kind", "filename", "size", "created_at")}


@app.get("/api/health")
async def health():
    """For the load balancer and uptime monitor: 200 when the API and database answer."""
    t = time.perf_counter()
    try:
        await db.fetch_one("select 1")
    except Exception as e:
        log.error("health: database not reachable: %s", type(e).__name__)
        raise HTTPException(503, "database not reachable") from e
    return {"ok": True, "db_ms": round((time.perf_counter() - t) * 1000, 1), "engine": ENGINE_VERSION}


@app.get("/api/me")
async def me(user: User = Depends(current_user)):
    return {"id": user.id, "email": user.email, "name": user.name, "role": user.role, "auth_mode": settings.auth_mode}


@app.get("/api/design-types")
async def design_types(user: User = Depends(current_user)):
    return catalog()


# ---- chats -------------------------------------------------------------------------------------------------------

@app.get("/api/chats")
async def list_chats(user: User = Depends(current_user)):
    return await db.fetch("select id, title, updated_at from chat where org_id = %s and user_id = %s order by updated_at desc limit 200",
                          user.org_id, user.id)


@app.post("/api/chats")
async def create_chat(user: User = Depends(engineer_user)):
    c = await db.fetch_one("insert into chat (org_id, user_id) values (%s, %s) returning id, title, updated_at", user.org_id, user.id)
    await audit.record(user.org_id, user.id, "chat.create", "chat", c["id"])
    return c


class ChatPatch(BaseModel):
    title: str = Field(min_length=1, max_length=120)


@app.patch("/api/chats/{chat_id}")
async def rename_chat(chat_id: uuid.UUID, body: ChatPatch, user: User = Depends(engineer_user)):
    await _chat(user, chat_id)
    await db.execute("update chat set title = %s where id = %s", body.title, chat_id)
    return {"ok": True}


@app.delete("/api/chats/{chat_id}")
async def delete_chat(chat_id: uuid.UUID, user: User = Depends(engineer_user)):
    await _chat(user, chat_id)
    # drafts go with the chat; approved designs and their drawings stay in the library
    await db.execute("delete from design where chat_id = %s and status <> 'approved'", chat_id)
    await db.execute("delete from chat where id = %s", chat_id)
    await audit.record(user.org_id, user.id, "chat.delete", "chat", chat_id)
    return {"ok": True}


@app.get("/api/chats/{chat_id}")
async def get_chat(chat_id: uuid.UUID, user: User = Depends(current_user)):
    """The conversation as the UI shows it: user messages, assistant text / thinking / tool calls, events,
    design cards (placed at the tool call that made them) and generated files."""
    c = await _chat(user, chat_id)
    rows = await db.fetch("select id, role, content, display, created_at from message where chat_id = %s order by id", chat_id)
    ds = [designs.public(d) for d in await db.fetch("select * from design where chat_id = %s order by version", chat_id)]
    files = [_file(f) for f in await db.fetch("select * from generated_file where chat_id = %s order by created_at", chat_id)]
    items = []
    for r in rows:
        if r["role"] == "user" and r["display"]:
            items.append({"type": "user", "id": r["id"], **r["display"], "created_at": r["created_at"]})
        elif r["role"] == "event":
            items.append({"type": "event", "id": r["id"], **r["display"], "created_at": r["created_at"]})
        elif r["role"] == "assistant":
            blocks = []
            for b in r["content"]:
                if b["type"] == "text":
                    blocks.append({"type": "text", "text": b["text"]})
                elif b["type"] == "thinking" and b.get("thinking"):
                    blocks.append({"type": "thinking", "text": b["thinking"]})
                elif b["type"] == "tool_use":
                    inp = b.get("input") if isinstance(b.get("input"), dict) else {}
                    blocks.append({"type": "tool", "id": b["id"], "name": b["name"], "design_type": inp.get("design_type")})
            items.append({"type": "assistant", "id": r["id"], "blocks": blocks, "created_at": r["created_at"]})
    return {"chat": c, "items": items, "designs": ds, "files": files, "running": await runlock.running(chat_id),
            "inputs": await designs.chat_inputs_summary(chat_id)}


class MessageIn(BaseModel):
    text: str = Field(min_length=1, max_length=20000)
    attachment_ids: list[uuid.UUID] = []


@app.post("/api/chats/{chat_id}/messages")
async def send_message(chat_id: uuid.UUID, body: MessageIn, user: User = Depends(engineer_user)):
    """Stores the message and streams the assistant's reply as server-sent events."""
    await _chat(user, chat_id)
    if not await runlock.acquire(chat_id):
        raise HTTPException(409, "The assistant is still answering in this chat")
    try:
        await loop.add_user_message(user, chat_id, body.text, body.attachment_ids)
    except Exception:
        await runlock.release(chat_id)
        raise
    await audit.record(user.org_id, user.id, "chat.message", "chat", chat_id, attachments=len(body.attachment_ids))

    async def events():
        lease = runlock.Renewer(chat_id)
        try:
            async for ev in loop.run(user, chat_id):
                await lease.tick()
                yield f"data: {json.dumps(ev, default=str)}\n\n"
        except Exception:
            log.exception("agent run failed in chat %s", chat_id)
            yield f"data: {json.dumps({'type': 'error', 'message': 'Something went wrong on the server. Please try again.'})}\n\n"
        finally:
            await runlock.release(chat_id)

    return StreamingResponse(events(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


# ---- uploads -----------------------------------------------------------------------------------------------------

IMAGE = {"image/png", "image/jpeg", "image/webp", "image/gif"}
SURVEY_EXT = {".csv", ".tsv", ".txt", ".xlsx", ".xlsm", ".kml", ".geojson", ".json", ".dxf", ".xyz", ".asc"}
MAX_UPLOAD = 25 * 1024 * 1024


@app.post("/api/uploads")
async def upload(file: UploadFile = File(...), chat_id: uuid.UUID | None = Form(default=None), user: User = Depends(engineer_user)):
    data = await file.read()
    if len(data) > MAX_UPLOAD:
        raise HTTPException(413, "File is larger than 25 MB")
    name = (file.filename or "file").replace("/", "_")
    ext = ("." + name.rsplit(".", 1)[-1].lower()) if "." in name else ""
    mime = file.content_type or mimetypes.guess_type(name)[0] or "application/octet-stream"
    if mime in IMAGE:
        kind = "image"
    elif mime == "application/pdf" or ext == ".pdf":
        kind, mime = "document", "application/pdf"
    elif ext in SURVEY_EXT:
        kind = "survey"
    else:
        raise HTTPException(415, "Supported: images (PNG, JPG, WEBP), PDF, and survey files (CSV, TXT, Excel .xlsx, KML, GeoJSON, DXF)")
    if chat_id:
        await _chat(user, chat_id)
    aid = uuid.uuid4()
    path = f"{user.org_id}/uploads/{aid}/{name}"
    await storage.put(path, data, mime)
    await audit.record(user.org_id, user.id, "file.upload", "attachment", aid, chat_id=str(chat_id) if chat_id else None,
                       kind=kind, size=len(data))
    return await db.fetch_one(
        """insert into attachment (id, org_id, user_id, chat_id, kind, filename, mime, size, storage_path)
           values (%s, %s, %s, %s, %s, %s, %s, %s, %s) returning id, kind, filename, mime, size""",
        aid, user.org_id, user.id, chat_id, kind, name, mime, len(data), path)


@app.get("/api/uploads/{attachment_id}")
async def get_upload(attachment_id: uuid.UUID, user: User = Depends(current_user)):
    a = await db.fetch_one("select * from attachment where id = %s and org_id = %s", attachment_id, user.org_id)
    if not a:
        raise HTTPException(404, "Not found")
    return Response(await storage.get(a["storage_path"]), media_type=a["mime"])


# ---- designs -----------------------------------------------------------------------------------------------------

async def _design(user: User, design_id: uuid.UUID, edit: bool = False) -> dict:
    """Anyone in the organisation can view a design (the library is shared); only the chat's owner changes it."""
    d = await designs.get(user.org_id, design_id)
    if not d:
        raise HTTPException(404, "Design not found")
    if edit:
        if not d["chat_id"]:
            raise HTTPException(409, "This design's chat was deleted; start a new chat to change it")
        await _chat(user, d["chat_id"])
    return d


async def _event(chat_id: uuid.UUID, text: str, display: dict) -> None:
    await db.execute("insert into message (chat_id, role, content, display, sent) values (%s, 'event', %s, %s, false)",
                     chat_id, db.J([{"type": "text", "text": text}]), db.J(display))


@app.get("/api/designs/{design_id}")
async def get_design(design_id: uuid.UUID, user: User = Depends(current_user)):
    d = await _design(user, design_id)
    files = await db.fetch("select * from generated_file where design_id = %s order by kind, filename", design_id)
    return {**designs.public(d), "files": [_file(f) for f in files]}


@app.get("/api/designs/{design_id}/preview.svg")
async def design_preview(design_id: uuid.UUID, sheet: int = 1, user: User = Depends(current_user)):
    d = await _design(user, design_id)
    sheets = d.get("sheets") or []
    if sheets and not 1 <= sheet <= len(sheets):
        raise HTTPException(404, "No such sheet")
    path = sheets[sheet - 1]["preview_path"] if sheets else d["preview_path"]
    return Response(await storage.get(path), media_type="image/svg+xml")


def _type_or_404(design_type: str) -> str:
    if design_type not in TYPES:
        raise HTTPException(404, f"Unknown design type '{design_type}'")
    return design_type


@app.get("/api/chats/{chat_id}/inputs/{design_type}")
async def get_inputs(chat_id: uuid.UUID, design_type: str, user: User = Depends(current_user)):
    await _chat(user, chat_id)
    return await designs.form(chat_id, _type_or_404(design_type))


class InputsUpdate(BaseModel):
    values: dict[str, object] = {}      # input id -> value (null clears)
    confirm: list[str] = []             # input ids whose suggested / photo-read value the engineer confirms


@app.put("/api/chats/{chat_id}/inputs/{design_type}")
async def update_inputs(chat_id: uuid.UUID, design_type: str, body: InputsUpdate, user: User = Depends(engineer_user)):
    """The engineer edits or confirms inputs in the form. Their values count as stated by the engineer."""
    await _chat(user, chat_id)
    _type_or_404(design_type)
    stored = await designs.stored_inputs(chat_id, design_type)
    errors, changed, confirmed = [], [], []
    for k, v in body.values.items():
        if v is None:
            if stored.pop(k, None) is not None:
                changed.append(f"{k} cleared")
            continue
        try:
            stored[k] = designs.make_value(design_type, k, v, "engineer", "inputs form")
            changed.append(f"{k} = {designs.value_text(design_type, {'id': k, **stored[k]})}")
        except KeyError:
            errors.append({"loc": [k], "msg": "not an input of this design type"})
        except InputError as e:
            errors.append({"loc": [k], "msg": str(e)})
    for k in body.confirm:
        if k in stored and not stored[k].get("confirmed", True):
            stored[k]["confirmed"] = True
            stored[k]["basis"] = (stored[k].get("basis") or "") + " (confirmed by the engineer)"
            confirmed.append(f"{k} = {designs.value_text(design_type, {'id': k, **stored[k]})}")
    if errors:
        raise HTTPException(422, errors)
    await designs.write_inputs(user.org_id, chat_id, design_type, stored)
    if changed or confirmed:
        await audit.record(user.org_id, user.id, "inputs.update", "chat", chat_id, design_type=design_type,
                           changed=[c.split(" ")[0] for c in changed], confirmed=[c.split(" ")[0] for c in confirmed])
        parts = ([f"changed {', '.join(changed)}"] if changed else []) + ([f"confirmed {', '.join(confirmed)}"] if confirmed else [])
        await _event(chat_id, f"The engineer updated the {design_type} inputs in the inputs form: {'; '.join(parts)}.",
                     {"text": f"{user.name or 'Engineer'} updated the {TYPES[design_type].title.lower()} inputs"})
    return await designs.form(chat_id, design_type)


@app.post("/api/chats/{chat_id}/inputs/{design_type}/import")
async def import_inputs(chat_id: uuid.UUID, design_type: str, file: UploadFile = File(...), input_id: str = Form(...),
                        offset_m: float | None = Form(default=None), user: User = Depends(engineer_user)):
    """The engineer fills a table input (survey levels, inflows) from a CSV, TXT or Excel file."""
    await _chat(user, chat_id)
    _type_or_404(design_type)
    data = await file.read()
    if len(data) > MAX_UPLOAD:
        raise HTTPException(413, "File is larger than 25 MB")
    name = (file.filename or "file").replace("/", "_")
    try:
        rec, note = await designs.import_table(user.org_id, chat_id, design_type, input_id, name, data, offset_m)
    except designs.DesignError as e:
        raise HTTPException(422, [{"loc": [input_id], "msg": str(e)}]) from e
    label = next(i.label for i in TYPES[design_type].inputs if i.id == input_id)
    await audit.record(user.org_id, user.id, "inputs.import", "chat", chat_id, design_type=design_type, input_id=input_id,
                       rows=len(rec["value"]))
    await _event(chat_id, f"The engineer imported {input_id} for {design_type} from the file {name}: "
                          f"{designs.value_text(design_type, {'id': input_id, **rec})}.",
                 {"text": f"{user.name or 'Engineer'} imported {label.lower()} from {name}"})
    return await designs.form(chat_id, design_type)


class RunIn(BaseModel):
    design_type: str
    title: str | None = Field(default=None, max_length=160)


@app.post("/api/chats/{chat_id}/designs")
async def run_design(chat_id: uuid.UUID, body: RunIn, user: User = Depends(engineer_user)):
    """The engineer runs the design from the current inputs: a new version, and an event so the assistant knows."""
    await _chat(user, chat_id)
    _type_or_404(body.design_type)
    last = await db.fetch_one("select title from design where chat_id = %s and design_type = %s order by version desc limit 1",
                              chat_id, body.design_type)
    title = body.title or (last["title"] if last else TYPES[body.design_type].title)
    try:
        d = await designs.create(user.org_id, chat_id, body.design_type, title=title, created_by="engineer",
                                 rationale="Run by the engineer from the inputs form.")
    except NotReady as e:
        raise HTTPException(409, f"Inputs not complete: missing {', '.join(e.status.missing) or 'none'}; "
                                 f"to confirm {', '.join(e.status.unconfirmed) or 'none'}") from e
    except Infeasible as e:
        raise HTTPException(422, e.message) from e
    await audit.record(user.org_id, user.id, "design.run", "design", d["id"], version=d["version"], design_type=body.design_type)
    await _event(chat_id, f"The engineer ran the {body.design_type} design from the inputs: v{d['version']} ({d['summary']}).\n"
                          + designs.describe(d),
                 {"text": f"{user.name or 'Engineer'} ran the design: v{d['version']}", "design_id": str(d["id"])})
    return designs.public(d)


class Approval(BaseModel):
    project: str | None = None
    reasons: dict[str, str] = {}        # warning flag id -> the engineer's reason


@app.post("/api/designs/{design_id}/approve")
async def approve_design(design_id: uuid.UUID, body: Approval, user: User = Depends(engineer_user)):
    d = await _design(user, design_id, edit=True)
    try:
        files = await designs.approve(user.org_id, user.id, user.name or user.email or "engineer", d, body.project, body.reasons)
    except designs.DesignError as e:
        raise HTTPException(409, str(e)) from e
    names = ", ".join(f["filename"] for f in files)
    await audit.record(user.org_id, user.id, "design.approve", "design", design_id, version=d["version"],
                       warnings_overridden=sorted(body.reasons), files=len(files))
    await _event(d["chat_id"], f"The engineer approved v{d['version']} ({d['summary']}). Issued: {names}."
                 + (f" Reasons for warnings: {json.dumps(body.reasons)}" if body.reasons else ""),
                 {"text": f"{user.name or 'Engineer'} approved v{d['version']}; drawings generated", "design_id": str(d["id"])})
    return {**designs.public(await designs.get(user.org_id, design_id)), "files": [_file(f) for f in files]}


# ---- library -----------------------------------------------------------------------------------------------------

@app.get("/api/library")
async def library(q: str = "", user: User = Depends(current_user)):
    """All generated files in the organisation, newest first, grouped by design."""
    rows = await db.fetch(
        """select f.*, d.title, d.version, d.summary, d.template_id, c.title as chat_title
           from generated_file f left join design d on d.id = f.design_id left join chat c on c.id = f.chat_id
           where f.org_id = %s and (%s = '' or d.title ilike %s or f.filename ilike %s or d.summary ilike %s)
           order by f.created_at desc limit 500""", user.org_id, q, f"%{q}%", f"%{q}%", f"%{q}%")
    groups: dict = {}
    for r in rows:
        g = groups.setdefault(r["design_id"], {"design_id": r["design_id"], "chat_id": r["chat_id"], "title": r["title"],
                                               "version": r["version"], "summary": r["summary"], "template_id": r["template_id"],
                                               "chat_title": r["chat_title"], "created_at": r["created_at"], "files": []})
        g["files"].append(_file(r))
    return list(groups.values())


@app.get("/api/files/{file_id}")
async def download(file_id: uuid.UUID, inline: bool = False, user: User = Depends(current_user)):
    f = await db.fetch_one("select * from generated_file where id = %s and org_id = %s", file_id, user.org_id)
    if not f:
        raise HTTPException(404, "File not found")
    disp = "inline" if inline else "attachment"
    if not inline:
        await audit.record(user.org_id, user.id, "file.download", "generated_file", file_id, filename=f["filename"])
    return Response(await storage.get(f["storage_path"]), media_type=designs.MIME.get(f["kind"], "application/octet-stream"),
                    headers={"Content-Disposition": f'{disp}; filename="{f["filename"]}"'})


# ---- administration ----------------------------------------------------------------------------------------------

@app.get("/api/admin/users")
async def admin_users(user: User = Depends(admin_user)):
    return await db.fetch("select id, email, name, role, created_at from app_user where org_id = %s order by created_at", user.org_id)


class RoleIn(BaseModel):
    role: Literal["viewer", "engineer", "admin"]


@app.patch("/api/admin/users/{user_id}")
async def admin_set_role(user_id: uuid.UUID, body: RoleIn, user: User = Depends(admin_user)):
    if user_id == user.id and body.role != "admin":
        raise HTTPException(409, "You cannot remove your own admin role; ask another admin")
    row = await db.fetch_one("update app_user set role = %s where id = %s and org_id = %s returning id, role",
                             body.role, user_id, user.org_id)
    if not row:
        raise HTTPException(404, "User not found")
    await audit.record(user.org_id, user.id, "user.role", "app_user", user_id, role=body.role)
    return row


@app.get("/api/admin/audit")
async def admin_audit(limit: int = 200, action: str = "", user: User = Depends(admin_user)):
    return await db.fetch(
        """select a.id, a.action, a.target_type, a.target_id, a.detail, a.created_at, u.email, u.name
           from audit_log a left join app_user u on u.id = a.user_id
           where a.org_id = %s and (%s = '' or a.action like %s) order by a.id desc limit %s""",
        user.org_id, action, f"{action}%", min(max(limit, 1), 1000))


@app.get("/api/admin/status")
async def admin_status(user: User = Depends(admin_user)):
    """What is configured (names and modes only, never secret values) and how busy the service is."""
    from .agent.loop import credentials_configured
    counts = await db.fetch_one(
        """select (select count(*) from chat where org_id = %s) as chats,
                  (select count(*) from design where org_id = %s) as designs,
                  (select count(*) from design where org_id = %s and status = 'approved') as approved,
                  (select count(*) from chat_run) as running""", user.org_id, user.org_id, user.org_id)
    return {"engine": ENGINE_VERSION, "uptime_s": round(time.time() - STARTED), "auth_mode": settings.auth_mode,
            "storage": settings.storage, "model": settings.model, "claude_credentials": credentials_configured(),
            "pool": db.pool.get_stats(), **counts}
