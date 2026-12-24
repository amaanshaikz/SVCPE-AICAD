"""Design inputs: the spec of what each design type needs, values with their source, and readiness.

Every value carries where it came from. Nothing is assumed silently:
- required / suggested inputs must have a value, and suggested or photo-read values count only once confirmed;
- default inputs are visible drafting conventions (editable);
- optional inputs refine the design when given.
"""
from __future__ import annotations

import re
from typing import Any, Literal

from pydantic import BaseModel, Field

from .core import Material
from .survey import ParseError, parse_chainage, parse_numbers, parse_table

Tier = Literal["required", "suggested", "default", "optional"]
Kind = Literal["number", "integer", "text", "choice", "bool", "layers", "list", "numbers", "table", "drawing"]
# engineer: stated by the engineer (brief, chat, inputs form). file: taken from an attached file the engineer gave.
# photo: read from a photo or drawing image (needs confirmation). suggested: proposed by the app or the assistant
# (needs confirmation). default: a drafting convention from the spec. drafted: a drawing the assistant drafted for a
# design that is stamped NOT ENGINEERED (the stamp and the engineer's approval stand in for confirmation).
Source = Literal["engineer", "file", "photo", "suggested", "default", "drafted"]
NEEDS_CONFIRMATION = {"photo", "suggested"}
MATERIALS = list(Material.__args__)  # type: ignore[attr-defined]


class Column(BaseModel):
    """A column of a table input (survey levels, inflows)."""
    id: str
    label: str
    kind: Literal["number", "chainage", "text"] = "number"
    unit: str = ""
    required: bool = True
    min: float | None = None
    max: float | None = None
    choices: list[str] | None = None          # a text column limited to these values


class Input(BaseModel):
    id: str
    label: str
    group: str
    kind: Kind
    tier: Tier
    unit: str = ""
    help: str = ""
    choices: list[str] | None = None
    min: float | None = None
    max: float | None = None
    when: str | None = Field(None, description="Python expression over other input ids; the input applies only when true")
    default: Any = None
    suggestions: dict[str, Any] | None = Field(None, description="Reference values the app can suggest, label -> value")
    suggestions_source: str = ""
    layer_flags: list[str] = Field(default_factory=list, description="Extra boolean fields allowed on each layer")
    columns: list[Column] | None = Field(None, description="Columns of a table input")
    min_rows: int = 0


class Value(BaseModel):
    value: Any
    source: Source
    basis: str = ""          # why / where from: "brief", "survey.csv", "past design T1", "Chow table"
    confirmed: bool = True


class InputError(ValueError):
    pass


def _num(inp: Input, v: Any, integer: bool) -> float | int:
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        try:
            v = float(str(v).strip())
        except ValueError as e:
            raise InputError(f"{inp.id}: expected a number") from e
    if integer:
        if float(v) != int(v):
            raise InputError(f"{inp.id}: expected a whole number")
        v = int(v)
    if inp.min is not None and v < inp.min:
        raise InputError(f"{inp.id}: must be at least {inp.min:g} {inp.unit}".rstrip())
    if inp.max is not None and v > inp.max:
        raise InputError(f"{inp.id}: must be at most {inp.max:g} {inp.unit}".rstrip())
    return v


def validate_value(inp: Input, v: Any) -> Any:
    """Normalise a value for an input, or raise InputError with a readable message."""
    if inp.kind in ("number", "integer"):
        return _num(inp, v, inp.kind == "integer")
    if inp.kind == "text":
        s = str(v).strip()
        if not s:
            raise InputError(f"{inp.id}: must not be empty")
        return s[:200]
    if inp.kind == "bool":
        if isinstance(v, bool):
            return v
        if str(v).lower() in ("true", "yes", "1"):
            return True
        if str(v).lower() in ("false", "no", "0"):
            return False
        raise InputError(f"{inp.id}: expected yes or no")
    if inp.kind == "choice":
        if v not in (inp.choices or []):
            raise InputError(f"{inp.id}: must be one of {', '.join(inp.choices or [])}")
        return v
    if inp.kind == "list":
        if isinstance(v, str):
            v = [x.strip() for x in v.split(",")]
        if not isinstance(v, list):
            raise InputError(f"{inp.id}: expected a list")
        return [str(x).strip()[:120] for x in v if str(x).strip()]
    if inp.kind == "numbers":
        try:
            nums = parse_numbers(v)
        except ParseError as e:
            raise InputError(f"{inp.id}: {e}") from e
        for x in nums:
            if (inp.min is not None and x < inp.min) or (inp.max is not None and x > inp.max):
                raise InputError(f"{inp.id}: {x:g} is outside {inp.min:g}..{inp.max:g} {inp.unit}".rstrip())
        return sorted(nums)
    if inp.kind == "table":
        return _table(inp, v)
    if inp.kind == "drawing":
        from pydantic import ValidationError

        from .drafting import Drawing
        try:
            return Drawing.model_validate(v).model_dump(mode="json")
        except ValidationError as e:
            errs = "; ".join(f"{'.'.join(str(x) for x in er['loc'])}: {er['msg']}" for er in e.errors()[:8])
            raise InputError(f"{inp.id}: {errs}") from e
    if inp.kind == "layers":
        if not isinstance(v, list) or not v:
            raise InputError(f"{inp.id}: expected at least one layer, top to bottom")
        out = []
        for i, L in enumerate(v):
            if not isinstance(L, dict):
                raise InputError(f"{inp.id}[{i}]: each layer needs name, material and thickness_mm")
            name = str(L.get("name", "")).strip()
            if not name:
                raise InputError(f"{inp.id}[{i}]: name is missing")
            if L.get("material") not in MATERIALS:
                raise InputError(f"{inp.id}[{i}]: material must be one of {', '.join(MATERIALS)}")
            try:
                t = float(L.get("thickness_mm"))
                extra = float(L.get("extra_width_m", 0) or 0)
            except (TypeError, ValueError) as e:
                raise InputError(f"{inp.id}[{i}]: thickness_mm must be a number") from e
            if not 0 < t <= 1000:
                raise InputError(f"{inp.id}[{i}]: thickness_mm must be between 0 and 1000")
            if not 0 <= extra <= 2:
                raise InputError(f"{inp.id}[{i}]: extra_width_m must be between 0 and 2")
            layer = {"name": name[:80], "material": L["material"], "thickness_mm": t, "extra_width_m": extra}
            for f in inp.layer_flags:
                layer[f] = bool(L.get(f, False))
            out.append(layer)
        return out
    raise InputError(f"{inp.id}: unsupported kind {inp.kind}")


def _table(inp: Input, v: Any) -> list[dict]:
    cols = inp.columns or []
    if isinstance(v, str):                       # pasted from a spreadsheet or a survey file
        try:
            v, _ = parse_table(v, [c.model_dump() for c in cols])
        except ParseError as e:
            raise InputError(f"{inp.id}: {e}") from e
    if not isinstance(v, list):
        raise InputError(f"{inp.id}: expected rows of {', '.join(c.id for c in cols)}")
    out = []
    for n, r in enumerate(v, 1):
        if isinstance(r, (list, tuple)):
            r = dict(zip([c.id for c in cols], r))
        if not isinstance(r, dict):
            raise InputError(f"{inp.id} row {n}: expected {', '.join(c.id for c in cols)}")
        rec: dict[str, Any] = {}
        for c in cols:
            x = r.get(c.id)
            if x is None or x == "":
                if c.required:
                    raise InputError(f"{inp.id} row {n}: {c.label} is missing")
                rec[c.id] = "" if c.kind == "text" else None
                continue
            if c.kind == "text":
                rec[c.id] = str(x).strip()[:120]
                if c.choices:
                    rec[c.id] = rec[c.id].lower().replace(" ", "_")
                    if rec[c.id] not in c.choices:
                        raise InputError(f"{inp.id} row {n}: {c.label} '{x}' is not one of {', '.join(c.choices)}")
                continue
            try:
                x = parse_chainage(x) if c.kind == "chainage" else float(x)
            except (ParseError, TypeError, ValueError) as e:
                raise InputError(f"{inp.id} row {n}: {c.label} must be a number") from e
            if (c.min is not None and x < c.min) or (c.max is not None and x > c.max):
                raise InputError(f"{inp.id} row {n}: {c.label} {x:g} is outside {c.min:g}..{c.max:g} {c.unit}".rstrip())
            rec[c.id] = x
        out.append(rec)
    if len(out) < inp.min_rows:
        raise InputError(f"{inp.id}: needs at least {inp.min_rows} rows")
    return out


def active(inp: Input, raw: dict[str, Any]) -> bool:
    if not inp.when:
        return True
    try:
        return bool(eval(inp.when, {"__builtins__": {}}, _Names(raw)))
    except Exception:  # an expression over a missing value is simply not active yet
        return False


class _Names(dict):
    """Unknown names evaluate to None so `when` expressions can refer to inputs not given yet."""
    def __missing__(self, key):
        return None


class Status(BaseModel):
    values: dict[str, Any]           # resolved values of active inputs (defaults filled in)
    sources: dict[str, Value]        # the stored value records actually used
    missing: list[str]               # active required/suggested inputs with no value
    unconfirmed: list[str]           # values that need the engineer's confirmation
    active: list[str]

    @property
    def ready(self) -> bool:
        return not self.missing and not self.unconfirmed


def resolve(spec: list[Input], stored: dict[str, dict | Value]) -> Status:
    vals = {k: (v if isinstance(v, Value) else Value(**v)) for k, v in stored.items()}
    raw = {k: v.value for k, v in vals.items()}
    for inp in spec:                                  # defaults take part in `when` expressions
        if inp.tier == "default" and inp.id not in raw:
            raw[inp.id] = inp.default
    values: dict[str, Any] = {}
    sources: dict[str, Value] = {}
    missing, unconfirmed, act = [], [], []
    for inp in spec:
        if not active(inp, raw):
            continue
        act.append(inp.id)
        v = vals.get(inp.id)
        if v is None or v.value is None:
            if inp.tier == "default":
                values[inp.id] = inp.default
                sources[inp.id] = Value(value=inp.default, source="default")
            elif inp.tier in ("required", "suggested"):
                missing.append(inp.id)
            continue
        values[inp.id] = v.value
        sources[inp.id] = v
        if not v.confirmed:
            unconfirmed.append(inp.id)
    return Status(values=values, sources=sources, missing=missing, unconfirmed=unconfirmed, active=act)


def prefixed(spec: list[Input], prefix: str, group_prefix: str, keep: set[str] = frozenset()) -> list[Input]:
    """Copy a spec with ids prefixed (for combined types), rewriting `when` expressions outside quotes."""
    ids = {i.id for i in spec} - set(keep)

    def rename(expr: str | None) -> str | None:
        if not expr:
            return expr
        parts = re.split(r"('[^']*'|\"[^\"]*\")", expr)
        for n, part in enumerate(parts):
            if n % 2 == 0:
                parts[n] = re.sub(r"\b([A-Za-z_][A-Za-z0-9_]*)\b", lambda m: prefix + m.group(1) if m.group(1) in ids else m.group(1), part)
        return "".join(parts)

    out = []
    for i in spec:
        if i.id in keep:
            continue
        out.append(i.model_copy(update={"id": prefix + i.id, "when": rename(i.when), "group": f"{group_prefix}: {i.group}"}))
    return out


def spec_text(spec: list[Input]) -> str:
    """The spec as compact text for the assistant."""
    lines, group = [], None
    for i in spec:
        if i.group != group:
            group = i.group
            lines.append(f"\n## {group}")
        bits = [f"- `{i.id}` ({i.tier}, {i.kind}{', ' + i.unit if i.unit else ''})"]
        bits.append(i.label)
        if i.choices:
            bits.append(f"choices: {', '.join(i.choices)}")
        if i.min is not None or i.max is not None:
            bits.append(f"range: {i.min if i.min is not None else ''}..{i.max if i.max is not None else ''}")
        if i.when:
            bits.append(f"only when: {i.when}")
        if i.tier == "default":
            bits.append(f"default: {i.default}")
        if i.suggestions:
            sug = "; ".join(f"{k} = {v}" for k, v in i.suggestions.items())
            bits.append(f"reference values ({i.suggestions_source}): {sug}")
        if i.columns:
            bits.append("rows of {" + ", ".join(f"{c.id}{' (' + c.unit + ')' if c.unit else ''}"
                                                 f"{' one of ' + '/'.join(c.choices) if c.choices else ''}"
                                                 f"{'' if c.required else ' optional'}"
                                                 for c in i.columns) + "}; pasted spreadsheet text is also accepted")
        if i.kind == "numbers":
            bits.append("a list of numbers (0+020 notation allowed)")
        if i.layer_flags:
            bits.append(f"layer fields: name, material, thickness_mm, extra_width_m, {', '.join(i.layer_flags)}")
        elif i.kind == "layers":
            bits.append("layer fields: name, material, thickness_mm, extra_width_m")
        if i.help:
            bits.append(i.help)
        lines.append(" | ".join(bits))
    return "\n".join(lines).strip()


def _show(v: Any) -> str:
    return f"{v:g}" if isinstance(v, float) else str(v)


def value_text(inp: Input | None, v: Any) -> str:
    """A value as people read it (calculation sheet, design card, assistant)."""
    unit = (inp.unit if inp else "") or ""
    if v is None:
        return ""
    if inp is not None and inp.kind == "table":
        cols = {c.id: c for c in inp.columns}
        ch = next((c.id for c in inp.columns if c.kind == "chainage"), None)
        if "kind" in cols and "w_m" in cols:
            floors = {r.get("floor") or 0 for r in v}
            return f"{len(v)} rooms on {len(floors)} floor{'s' if len(floors) > 1 else ''}"
        if ch and "ground_level_m" in cols:
            chs = [r[ch] for r in v]
            return f"{len(v)} levels, Ch {_show(min(chs))} to {_show(max(chs))} (listed in the bed levels table)"
        parts = []
        for r in v:
            bits = [f"{_show(r[c.id])} {c.unit}".strip() for c in inp.columns
                    if c.id != ch and c.kind != "text" and r.get(c.id) is not None]
            txt = ", ".join(bits) + (f" at Ch {_show(r[ch])}" if ch else "")
            names = [str(r[c.id]) for c in inp.columns if c.kind == "text" and r.get(c.id)]
            parts.append(txt + (f" ({', '.join(names)})" if names else ""))
        return "; ".join(parts) if len(parts) <= 8 else f"{len(parts)} rows"
    if inp is not None and inp.kind == "drawing":
        return f"{v.get('title', 'drawing')}: {len(v.get('entities', []))} elements"
    if isinstance(v, list) and v and isinstance(v[0], dict):
        return " / ".join(f"{L['name']} {L['thickness_mm']:g} mm" for L in v)
    if isinstance(v, list):
        return ", ".join(_show(x) for x in v) + (f" {unit}" if unit and v else "")
    if isinstance(v, bool):
        return "yes" if v else "no"
    if unit == "1 in N":
        return f"1 in {_show(v)}"
    return f"{_show(v)} {unit}".strip()
