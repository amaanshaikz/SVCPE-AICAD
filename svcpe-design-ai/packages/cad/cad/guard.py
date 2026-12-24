"""Guardrails, in three layers.

1. Universal checks (always on): geometry, buildability and physics. A `stop` blocks approval; a `warning` needs
   the engineer's written reason; a `note` is information.
2. Profiles (optional, per organisation): company / state / agency practice, e.g. "svcpe-practice". Profile rules
   are warnings only: the engineer may depart from them with a reason.
3. Everything beyond is the engineer's judgement.
"""
from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any, Callable, Literal

import yaml
from pydantic import BaseModel

from .core import Check as TemplateCheck

Level = Literal["stop", "warning", "note"]
PROFILE_DIR = Path(__file__).with_name("profiles")


class Flag(BaseModel):
    id: str
    layer: Literal["universal", "profile"]
    level: Level
    message: str
    source: str = ""
    profile: str | None = None


@dataclass
class Ctx:
    """What a universal check sees: resolved input values, calculated results and the template parameters."""
    v: dict[str, Any]
    r: dict[str, Any]
    p: Any


@dataclass
class UniversalCheck:
    id: str
    level: Level
    description: str
    source: str
    fn: Callable[[Ctx], str | bool | None]


_UNIVERSAL: dict[str, list[UniversalCheck]] = {}


def universal(type_id: str, id: str, level: Level, description: str, source: str):
    """Register a universal check. The function returns a message (or True for the description) when it fires."""
    def deco(fn: Callable[[Ctx], str | bool | None]):
        _UNIVERSAL.setdefault(type_id, []).append(UniversalCheck(id, level, description, source, fn))
        return fn
    return deco


def include(type_id: str, from_type: str, prefix: str, adapt: Callable[[Ctx], Ctx]) -> None:
    """Reuse another type's universal checks (combined types), with ids prefixed and the context adapted."""
    for c in list(_UNIVERSAL.get(from_type, [])):
        _UNIVERSAL.setdefault(type_id, []).append(
            UniversalCheck(prefix + c.id, c.level, c.description, c.source, lambda ctx, f=c.fn: f(adapt(ctx))))


def run_universal(type_id: str, ctx: Ctx) -> list[Flag]:
    out = []
    for c in _UNIVERSAL.get(type_id, []):
        res = c.fn(ctx)
        if res:
            out.append(Flag(id=c.id, layer="universal", level=c.level,
                            message=c.description if res is True else str(res), source=c.source))
    return out


def universal_doc(type_id: str) -> list[dict]:
    return [dict(id=c.id, level=c.level, description=c.description, source=c.source) for c in _UNIVERSAL.get(type_id, [])]


def from_template(checks: list[TemplateCheck], prefix: str = "") -> list[Flag]:
    """Template geometry checks are universal: an error means the section cannot be drawn or built as given."""
    level = {"error": "stop", "warning": "warning", "info": "note"}
    return [Flag(id=f"geometry.{prefix}{c.param}", layer="universal", level=level[c.level], message=c.message,
                 source=c.source or "geometry") for c in checks]


# ---- profiles ----------------------------------------------------------------------------------------------------

@lru_cache
def profiles() -> dict[str, dict]:
    out = {}
    for f in sorted(PROFILE_DIR.glob("*.yaml")):
        data = yaml.safe_load(f.read_text())
        out[f.stem] = data
    return out


def profile_doc(names: list[str], template_ids: list[str]) -> list[dict]:
    out = []
    for n in names:
        p = profiles().get(n)
        if not p:
            continue
        for tid in template_ids:
            for r in p.get("rules", {}).get(tid, []):
                out.append(dict(profile=n, id=r["id"], message=r["message"], source=r.get("source", "")))
    return out


def profile_tables(names: list[str], key: str) -> list[dict]:
    """Rows of a data table (e.g. pavement_catalogue) from the active profiles, each tagged with its profile."""
    return [{**r, "profile": n} for n in names for r in (profiles().get(n) or {}).get(key, [])]


def road_facts(p) -> dict:
    top = p.layers[0]
    return dict(
        road_type=p.road_type, width_m=p.width_m, top_mm=top.thickness_mm, top_material=top.material,
        has_lean_base=any(L.material == "lean_concrete" for L in p.layers[1:]) or bool(p.existing_base_note),
        joint_spacing_m=p.joint_spacing_m, camber_pct=p.camber_pct, is_widening=p.widening is not None,
        has_shoulder=p.shoulder is not None,
    )


def drain_facts(p) -> dict:
    c = p.cover_slab
    return dict(
        clear_width_mm=p.clear_width_mm, wall_thickness_mm=p.wall_thickness_mm, wall_height_mm=p.wall_height_mm,
        wall_material=p.wall_material, freeboard_mm=p.freeboard_mm, base_top_mm=p.base_layers[0].thickness_mm,
        has_cover_slab=c is not None, slab_mm=c.thickness_mm if c else 0, slab_steel=c.steel_kg_per_cum if c else 0,
    )


FACTS = {"road_section": road_facts, "rect_drain": drain_facts}


def _run_rules(profile: str, rules: list[dict], facts: dict, prefix: str) -> list[Flag]:
    out = []
    env = {"__builtins__": {}}
    for r in rules:
        if r.get("when") and not eval(r["when"], env, facts):
            continue
        if not eval(r["check"], env, facts):
            src = r.get("source", "")
            if not r.get("reviewed"):
                src = (src + "; " if src else "") + "not yet reviewed by the profile owner"
            out.append(Flag(id=f"{profile}.{prefix}{r['id']}", layer="profile", level="warning",
                            message=r["message"], source=src, profile=profile))
    return out


def run_profiles(names: list[str], parts: list[tuple[str, Any, str]]) -> list[Flag]:
    """parts: (template_id, template params, id prefix) for each section in the design."""
    out = []
    for n in names:
        p = profiles().get(n)
        if not p:
            continue
        for tid, params, prefix in parts:
            rules = p.get("rules", {}).get(tid, [])
            if rules:
                out += _run_rules(n, rules, FACTS[tid](params), prefix)
    return out
