"""Async Postgres access: one pool, three helpers. JSON columns come back as Python objects."""
from __future__ import annotations

from typing import Any

from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from psycopg_pool import AsyncConnectionPool

from .config import settings

pool = AsyncConnectionPool(settings.database_url, min_size=1, max_size=10, open=False,
                           kwargs={"row_factory": dict_row, "autocommit": True, "prepare_threshold": None})


def J(v: Any) -> Jsonb:
    """Wrap a value for a jsonb parameter."""
    return Jsonb(v)


async def fetch(sql: str, *args) -> list[dict]:
    async with pool.connection() as c:
        cur = await c.execute(sql, args)
        return await cur.fetchall()


async def fetch_one(sql: str, *args) -> dict | None:
    async with pool.connection() as c:
        cur = await c.execute(sql, args)
        return await cur.fetchone()


async def execute(sql: str, *args) -> None:
    async with pool.connection() as c:
        await c.execute(sql, args)
