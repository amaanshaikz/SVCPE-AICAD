"""Finding similar past designs: SQL filters + full-text rank, blended with vector similarity when
embeddings are configured (Voyage now; a self-hosted model later only changes embed())."""
from __future__ import annotations

import uuid

import httpx

from . import db
from .config import settings


async def embed(texts: list[str], input_type: str) -> list[list[float]] | None:
    if not settings.voyage_api_key or not texts:
        return None
    async with httpx.AsyncClient(timeout=30) as c:
        r = await c.post("https://api.voyageai.com/v1/embeddings",
                         headers={"Authorization": f"Bearer {settings.voyage_api_key}"},
                         json={"input": texts, "model": settings.voyage_model, "input_type": input_type})
        r.raise_for_status()
        return [d["embedding"] for d in sorted(r.json()["data"], key=lambda d: d["index"])]


def _vec(v: list[float]) -> str:
    return "[" + ",".join(f"{x:.6f}" for x in v) + "]"


async def search_records(org_id: uuid.UUID, query: str, structure: str | None = None,
                         road_type: str | None = None, limit: int = 5) -> list[dict]:
    where = ["r.org_id = %s", "r.review_status = 'approved'"]
    args: list = [org_id]
    if structure:
        where.append("r.structure = %s")
        args.append(structure)
    if road_type:
        where.append("coalesce(r.params->>'road_type', r.params->'road'->>'road_type', '') = %s")
        args.append(road_type)
    qv = None
    try:
        e = await embed([query], "query")
        qv = _vec(e[0]) if e else None
    except httpx.HTTPError:
        qv = None   # search still works on text if the embedding service is down
    text_rank = "ts_rank(r.search_text, websearch_to_tsquery('english', %s))"
    if qv:
        score = f"(0.7 * coalesce(1 - (r.embedding <=> %s::vector), 0) + 0.3 * least({text_rank}, 1))"
        sargs = [qv, query]
    else:
        # OR the query words together so a long natural-language query still matches
        score = "ts_rank(r.search_text, to_tsquery('english', %s))"
        words = [w for w in "".join(ch if ch.isalnum() else " " for ch in query.lower()).split() if len(w) > 1]
        sargs = [" | ".join(words) or "road"]
    sql = f"""select r.id, r.label, r.template_id, r.structure, r.summary, r.context, r.params, r.preview_path,
                     p.name as project, p.place, p.district, p.agency, p.scheme, p.source, {score} as score
              from design_record r join project p on p.id = r.project_id
              where {' and '.join(where)}
              order by score desc, (p.source = 'svcpe') desc limit %s"""
    return await db.fetch(sql, *sargs, *args, limit)
