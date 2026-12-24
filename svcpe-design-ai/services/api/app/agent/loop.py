"""One chat turn: store the user's message, then call Claude and run its tools until it answers.

History rule: the `message` table holds exactly what was sent to / returned by the API, append-only, so prompt
caching and preserved thinking keep working. App events (approvals, engineer edits) are not inserted into the past;
they are folded into the next user message as <app_event> text.
"""
from __future__ import annotations

import base64
import logging
import uuid
from collections.abc import AsyncIterator

import anthropic

from cad.survey import ParseError, file_text

from .. import db
from ..auth import User
from ..config import settings
from ..storage import storage
from .prompt import system_blocks
from .tools import TOOLS, ToolContext, run_tool

log = logging.getLogger("svcpe.agent")
client = anthropic.AsyncAnthropic()


def credentials_configured() -> bool:
    """Whether Claude credentials are set up (an API key, a token or an `ant auth login` profile); never the values."""
    import os
    from pathlib import Path
    return bool(os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN")
                or (Path.home() / ".config" / "anthropic").exists())
BETAS = ["server-side-fallback-2026-07-01"]
MAX_TOKENS = 32000


async def _expand(block: dict) -> dict:
    """Attachments are stored as references and expanded to base64 at send time (same bytes every time)."""
    if block.get("type") == "stored_image":
        data = base64.b64encode(await storage.get(block["path"])).decode()
        return {"type": "image", "source": {"type": "base64", "media_type": block["media_type"], "data": data}}
    if block.get("type") == "stored_document":
        data = base64.b64encode(await storage.get(block["path"])).decode()
        return {"type": "document", "title": block.get("title"),
                "source": {"type": "base64", "media_type": "application/pdf", "data": data}}
    return block


async def history(chat_id: uuid.UUID) -> list[dict]:
    rows = await db.fetch("select role, content from message where chat_id = %s and role <> 'event' order by id", chat_id)
    msgs: list[dict] = []
    for r in rows:
        content = [await _expand(b) for b in r["content"]]
        if msgs and msgs[-1]["role"] == r["role"]:      # e.g. a user turn after a declined reply
            msgs[-1]["content"].extend(content)
        else:
            msgs.append({"role": r["role"], "content": content})
    return msgs


async def _store(chat_id: uuid.UUID, role: str, content: list[dict], display: dict | None = None) -> None:
    await db.execute("insert into message (chat_id, role, content, display) values (%s, %s, %s, %s)",
                     chat_id, role, db.J(content), db.J(display or {}))


async def add_user_message(user: User, chat_id: uuid.UUID, text: str, attachment_ids: list[uuid.UUID]) -> None:
    events = await db.fetch("select id, content from message where chat_id = %s and role = 'event' and not sent order by id", chat_id)
    blocks: list[dict] = [{"type": "text", "text": f"<app_event>{e['content'][0]['text']}</app_event>"} for e in events]
    shown = []
    for aid in attachment_ids:
        a = await db.fetch_one("select * from attachment where id = %s and org_id = %s", aid, user.org_id)
        if not a:
            continue
        shown.append({"id": str(a["id"]), "filename": a["filename"], "kind": a["kind"], "mime": a["mime"]})
        if a["kind"] == "image":
            blocks.append({"type": "stored_image", "path": a["storage_path"], "media_type": a["mime"]})
        elif a["kind"] == "document":
            blocks.append({"type": "stored_document", "path": a["storage_path"], "title": a["filename"]})
        else:   # survey and other text files (spreadsheets as tab-separated rows): include the text (first 60 kB)
            try:
                raw = file_text(a["filename"], await storage.get(a["storage_path"]))
            except ParseError as e:
                raw = f"(could not read the file: {e})"
            more = len(raw) > 60000
            blocks.append({"type": "text", "text": f"<attached_file name=\"{a['filename']}\">\n{raw[:60000]}\n"
                                                   + ("(file continues; import_table_from_file reads all of it)\n" if more else "")
                                                   + "</attached_file>"})
        await db.execute("update attachment set chat_id = %s where id = %s", chat_id, aid)
    blocks.append({"type": "text", "text": text})
    await _store(chat_id, "user", blocks, {"text": text, "attachments": shown})
    if events:
        await db.execute("update message set sent = true where id = any(%s)", [e["id"] for e in events])
    first = await db.fetch_one("select title from chat where id = %s", chat_id)
    if first and first["title"] == "New chat":
        title = " ".join(text.split())[:60] or "New chat"
        await db.execute("update chat set title = %s where id = %s", title, chat_id)


async def run(user: User, chat_id: uuid.UUID) -> AsyncIterator[dict]:
    """Yields UI events: thinking / text deltas, tool calls, design cards, errors, done."""
    ctx = ToolContext(org_id=user.org_id, chat_id=chat_id)
    json_retries = 0
    for _ in range(settings.max_agent_steps):
        messages = await history(chat_id)
        try:
            async with client.beta.messages.stream(
                model=settings.model, max_tokens=MAX_TOKENS, system=system_blocks(), messages=messages, tools=TOOLS,
                tool_choice={"type": "auto"}, thinking={"type": "adaptive", "display": "summarized"},
                output_config={"effort": settings.effort}, cache_control={"type": "ephemeral"},
                betas=BETAS, fallbacks="default",
            ) as stream:
                async for ev in stream:
                    if ev.type == "content_block_start" and ev.content_block.type == "tool_use":
                        yield {"type": "tool_start", "id": ev.content_block.id, "name": ev.content_block.name}
                    elif ev.type == "content_block_start" and ev.content_block.type in ("text", "thinking"):
                        yield {"type": "block_start", "kind": ev.content_block.type}
                    elif ev.type == "content_block_delta":
                        if ev.delta.type == "text_delta":
                            yield {"type": "text", "text": ev.delta.text}
                        elif ev.delta.type == "thinking_delta":
                            yield {"type": "thinking", "text": ev.delta.thinking}
                final = await stream.get_final_message()
            json_retries = 0
        except ValueError:
            # tool input JSON the SDK could not parse: no tool_use id to answer, so re-issue the turn (bounded)
            json_retries += 1
            if json_retries > 2:
                yield {"type": "error", "message": "The assistant produced an unreadable tool call. Please try again."}
                return
            continue
        except anthropic.APIStatusError as e:
            yield {"type": "error", "message": f"AI service error ({e.status_code}): {getattr(e, 'message', e)}"}
            return
        except anthropic.APIConnectionError:
            yield {"type": "error", "message": "Could not reach the AI service. Please try again."}
            return
        except TypeError as e:
            if "authentication" not in str(e):
                raise
            log.error("Claude credentials missing: %s", e)
            yield {"type": "error", "message": "The AI service is not configured on the server (no Claude credentials)."}
            return

        tool_uses = [b for b in final.content if b.type == "tool_use"]
        if final.stop_reason == "refusal":
            yield {"type": "error", "message": "The assistant declined this request. Please rephrase it."}
            return
        if final.stop_reason == "max_tokens" and tool_uses:
            yield {"type": "error", "message": "The reply was cut off. Please ask again in smaller steps."}
            return
        await _store(chat_id, "assistant", [b.model_dump(mode="json", by_alias=True, exclude_none=True) for b in final.content])
        if not tool_uses:
            break
        results = []
        for b in tool_uses:
            text, is_error = await run_tool(ctx, b.name, b.input, b.id)
            results.append({"type": "tool_result", "tool_use_id": b.id, "content": text, **({"is_error": True} if is_error else {})})
            dtype = b.input.get("design_type") if isinstance(b.input, dict) else None
            yield {"type": "tool_done", "id": b.id, "name": b.name, "is_error": is_error, "design_type": dtype}
            for e in ctx.events:
                yield e
            ctx.events.clear()
        await _store(chat_id, "user", results)
    else:
        yield {"type": "error", "message": "Stopped after too many steps."}
    await db.execute("update chat set updated_at = now() where id = %s", chat_id)
    yield {"type": "done"}
