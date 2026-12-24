"""File storage: a local folder in development, a private Supabase Storage bucket in production."""
from __future__ import annotations

import asyncio
from pathlib import Path

import httpx

from .config import settings


class LocalStorage:
    def __init__(self, root: str):
        self.root = Path(root).resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def _p(self, path: str) -> Path:
        p = (self.root / path).resolve()
        if not p.is_relative_to(self.root):
            raise ValueError("path escapes storage root")
        return p

    async def put(self, path: str, data: bytes, content_type: str) -> None:
        p = self._p(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        await asyncio.to_thread(p.write_bytes, data)

    async def get(self, path: str) -> bytes:
        return await asyncio.to_thread(self._p(path).read_bytes)


class SupabaseStorage:
    def __init__(self, url: str, key: str, bucket: str):
        self.base = f"{url}/storage/v1/object/{bucket}"
        self.h = {"Authorization": f"Bearer {key}", "apikey": key}

    async def put(self, path: str, data: bytes, content_type: str) -> None:
        async with httpx.AsyncClient(timeout=60) as c:
            r = await c.post(f"{self.base}/{path}", content=data, headers={**self.h, "Content-Type": content_type, "x-upsert": "true"})
            r.raise_for_status()

    async def get(self, path: str) -> bytes:
        async with httpx.AsyncClient(timeout=60) as c:
            r = await c.get(f"{self.base}/{path}", headers=self.h)
            r.raise_for_status()
            return r.content


storage = (SupabaseStorage(settings.supabase_url, settings.supabase_service_key, settings.storage_bucket)
           if settings.storage == "supabase" else LocalStorage(settings.storage_dir))
