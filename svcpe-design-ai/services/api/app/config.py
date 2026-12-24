"""All settings come from environment variables (see .env.example). Nothing else reads os.environ."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path


def _load_dotenv() -> None:
    """Minimal .env loader (repo root), so local runs need no extra package. Real env vars win."""
    root = Path(__file__).resolve().parents[3]
    for p in (root / ".env", root.parent / ".env"):  # project folder first, then the folder holding it
        if p.exists():
            for line in p.read_text().splitlines():
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    k, v = line.split("=", 1)
                    os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


_load_dotenv()


def _env(k: str, default: str = "") -> str:
    return os.environ.get(k, default)


@dataclass(frozen=True)
class Settings:
    database_url: str = field(default_factory=lambda: _env("DATABASE_URL", "postgresql://svcpe:svcpe@localhost:54329/svcpe"))
    # auth: "dev" (single local user, no login) or "supabase" (verify Supabase JWTs)
    auth_mode: str = field(default_factory=lambda: _env("AUTH_MODE", "dev"))
    supabase_url: str = field(default_factory=lambda: _env("SUPABASE_URL").rstrip("/"))
    supabase_jwt_secret: str = field(default_factory=lambda: _env("SUPABASE_JWT_SECRET"))
    supabase_service_key: str = field(default_factory=lambda: _env("SUPABASE_SERVICE_ROLE_KEY"))
    org_name: str = field(default_factory=lambda: _env("ORG_NAME", "SVCPE"))
    # storage: "local" (folder) or "supabase" (Storage bucket)
    storage: str = field(default_factory=lambda: _env("STORAGE", "local"))
    storage_dir: str = field(default_factory=lambda: _env("STORAGE_DIR", str(Path(__file__).resolve().parents[3] / ".data" / "storage")))
    storage_bucket: str = field(default_factory=lambda: _env("STORAGE_BUCKET", "svcpe"))
    # AI
    model: str = field(default_factory=lambda: _env("CLAUDE_MODEL", "claude-opus-5-5"))
    effort: str = field(default_factory=lambda: _env("CLAUDE_EFFORT", "high"))
    max_agent_steps: int = field(default_factory=lambda: int(_env("MAX_AGENT_STEPS", "12")))
    voyage_api_key: str = field(default_factory=lambda: _env("VOYAGE_API_KEY"))
    voyage_model: str = field(default_factory=lambda: _env("VOYAGE_MODEL", "voyage-3.5"))
    cors_origins: list[str] = field(default_factory=lambda: _env("CORS_ORIGINS", "http://localhost:3000").split(","))
    admin_emails: set[str] = field(default_factory=lambda: {e.strip().lower() for e in _env("ADMIN_EMAILS").split(",") if e.strip()})


settings = Settings()
