"""Audit log: who did what, when. Every change to a chat, its inputs and designs, every approval and every
download of a generated file is recorded. Failures to write the log are logged and never block the work."""
from __future__ import annotations

import logging
import uuid
from typing import Any

from . import db

log = logging.getLogger("svcpe.audit")


async def record(org_id: uuid.UUID, user_id: uuid.UUID | None, action: str, target_type: str | None = None,
                 target_id: Any = None, **detail: Any) -> None:
    try:
        await db.execute(
            "insert into audit_log (org_id, user_id, action, target_type, target_id, detail) values (%s, %s, %s, %s, %s, %s)",
            org_id, user_id, action, target_type, str(target_id) if target_id is not None else None, db.J(detail))
    except Exception:  # the log must not break the work; the failure itself is logged
        log.exception("audit write failed: %s %s %s", action, target_type, target_id)
