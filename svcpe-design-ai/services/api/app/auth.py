"""Who is calling. AUTH_MODE=dev gives one local user (an admin); AUTH_MODE=supabase verifies the Supabase JWT
sent by the web app and adds first-time users to the organisation.

Roles: viewer (reads the library and issued files), engineer (designs, approves), admin (engineer + users and the
audit log). New users are engineers; emails in ADMIN_EMAILS become admins; an admin changes roles in the app."""
from __future__ import annotations

import uuid
from dataclasses import dataclass
from functools import lru_cache

import jwt
from fastapi import Depends, Header, HTTPException

from . import db
from .config import settings

DEV_USER_ID = uuid.UUID("00000000-0000-0000-0000-000000000001")


@dataclass
class User:
    id: uuid.UUID
    org_id: uuid.UUID
    email: str
    name: str
    role: str


async def ensure_org() -> uuid.UUID:
    row = await db.fetch_one("insert into org (name) values (%s) on conflict (name) do update set name = excluded.name returning id", settings.org_name)
    return row["id"]


async def _upsert(uid: uuid.UUID, email: str, name: str, admin: bool = False) -> User:
    org = await ensure_org()
    admin = admin or email.lower() in settings.admin_emails
    row = await db.fetch_one(
        """insert into app_user (id, org_id, email, name, role) values (%s, %s, %s, %s, %s)
           on conflict (id) do update set email = excluded.email,
             role = case when %s then 'admin' else app_user.role end
           returning *""", uid, org, email, name, "admin" if admin else "engineer", admin)
    return User(row["id"], row["org_id"], row["email"] or "", row["name"] or "", row["role"])


@lru_cache
def _jwks() -> jwt.PyJWKClient:
    return jwt.PyJWKClient(f"{settings.supabase_url}/auth/v1/.well-known/jwks.json", cache_keys=True)


def _verify(token: str) -> dict:
    hdr = jwt.get_unverified_header(token)
    if hdr.get("alg") == "HS256":
        if not settings.supabase_jwt_secret:
            raise HTTPException(401, "Server has no SUPABASE_JWT_SECRET for HS256 tokens")
        return jwt.decode(token, settings.supabase_jwt_secret, algorithms=["HS256"], audience="authenticated")
    key = _jwks().get_signing_key_from_jwt(token).key
    return jwt.decode(token, key, algorithms=["RS256", "ES256"], audience="authenticated")


async def current_user(authorization: str = Header(default="")) -> User:
    if settings.auth_mode == "dev":
        return await _upsert(DEV_USER_ID, "engineer@localhost", "Dev Engineer", admin=True)
    if not authorization.lower().startswith("bearer "):
        raise HTTPException(401, "Sign in required")
    try:
        claims = _verify(authorization.split(" ", 1)[1])
    except jwt.PyJWTError as e:
        raise HTTPException(401, f"Invalid session: {e}") from e
    meta = claims.get("user_metadata") or {}
    return await _upsert(uuid.UUID(claims["sub"]), claims.get("email", ""), meta.get("full_name") or claims.get("email", ""))


async def engineer_user(user: User = Depends(current_user)) -> User:
    """Changes (chats, inputs, runs, approvals, uploads) need an engineer or admin."""
    if user.role not in ("engineer", "admin"):
        raise HTTPException(403, "Your role is viewer: ask an admin for engineer access to make changes")
    return user


async def admin_user(user: User = Depends(current_user)) -> User:
    if user.role != "admin":
        raise HTTPException(403, "Admins only")
    return user
