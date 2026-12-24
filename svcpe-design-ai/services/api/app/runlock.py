"""One assistant run per chat, held as a lease row in Postgres so it works across API processes.
A lease not renewed for LEASE_MINUTES is treated as abandoned (the process died) and can be taken over."""
from __future__ import annotations

import os
import socket
import time
import uuid

from . import db

LEASE_MINUTES = 15
HOLDER = f"{socket.gethostname()}:{os.getpid()}"


async def acquire(chat_id: uuid.UUID) -> bool:
    row = await db.fetch_one(
        f"""insert into chat_run (chat_id, holder) values (%s, %s)
            on conflict (chat_id) do update set started_at = now(), renewed_at = now(), holder = excluded.holder
              where chat_run.renewed_at < now() - interval '{LEASE_MINUTES} minutes'
            returning chat_id""", chat_id, HOLDER)
    return row is not None


async def renew(chat_id: uuid.UUID) -> None:
    await db.execute("update chat_run set renewed_at = now() where chat_id = %s and holder = %s", chat_id, HOLDER)


async def release(chat_id: uuid.UUID) -> None:
    await db.execute("delete from chat_run where chat_id = %s and holder = %s", chat_id, HOLDER)


async def running(chat_id: uuid.UUID) -> bool:
    row = await db.fetch_one(
        f"select 1 from chat_run where chat_id = %s and renewed_at >= now() - interval '{LEASE_MINUTES} minutes'", chat_id)
    return row is not None


class Renewer:
    """Renews the lease at most once a minute while a run streams."""
    def __init__(self, chat_id: uuid.UUID):
        self.chat_id, self.last = chat_id, time.monotonic()

    async def tick(self) -> None:
        if time.monotonic() - self.last > 60:
            self.last = time.monotonic()
            await renew(self.chat_id)
