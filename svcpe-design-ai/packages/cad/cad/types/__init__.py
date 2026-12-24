"""Engineered design types: inputs -> calculations -> section parameters -> geometry, quantities and guardrails.

    from cad.types import run_design
    result = run_design("drain", stored_values, profiles=["svcpe-practice"])

`stored_values` maps input id -> {value, source, basis, confirmed}. run_design raises NotReady while inputs are
missing or unconfirmed, and Infeasible when the inputs admit no valid design (with the calculation so far).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Literal

from pydantic import BaseModel

from .. import guard
from ..calc.sheet import Step
from ..core import QtyRow, Template
from ..inputs import Input, Status, Value, resolve, spec_text

ENGINE_VERSION = "0.3.0"


class NotReady(Exception):
    def __init__(self, status: Status):
        self.status = status
        super().__init__("inputs incomplete")


class Infeasible(Exception):
    def __init__(self, message: str, steps: list[Step]):
        self.message = message
        self.steps = steps
        super().__init__(message)


@dataclass
class Computed:
    params: dict                                  # template parameters
    steps: list[Step] = field(default_factory=list)
    results: dict = field(default_factory=dict)   # machine-readable results (checks use them)
    table: list[tuple[str, str]] = field(default_factory=list)   # results for people
    template_id: str | None = None                # a different template than the type's own (e.g. drain by reaches)


@dataclass
class DesignType:
    id: str
    title: str
    description: str
    template: type[Template]
    inputs: list[Input]
    compute: Callable[[dict[str, Any]], Computed]
    profile_parts: Callable[[Any], list[tuple[str, Any, str]]]
    level: Literal["engineered", "drafted"] = "engineered"
    profile_check: Callable[[list[str], Any], list] | None = None   # profile data beyond rules (e.g. a pavement catalogue)

    def spec_text(self) -> str:
        return spec_text(self.inputs)


class InputRecord(BaseModel):
    id: str
    label: str
    unit: str
    value: Any
    source: str
    basis: str = ""


class DesignResult(BaseModel):
    design_type: str
    level: str
    template_id: str
    params: dict
    summary: str
    heading: str
    inputs: list[InputRecord]
    steps: list[Step]
    results: dict
    table: list[tuple[str, str]]
    flags: list[guard.Flag]
    quantities: list[QtyRow]
    engine_version: str = ENGINE_VERSION

    @property
    def stops(self) -> list[guard.Flag]:
        return [f for f in self.flags if f.level == "stop"]


TYPES: dict[str, DesignType] = {}


def register(t: DesignType) -> DesignType:
    TYPES[t.id] = t
    return t


def get_type(type_id: str) -> DesignType:
    if type_id not in TYPES:
        raise KeyError(f"Unknown design type '{type_id}'. Available: {', '.join(TYPES)}")
    return TYPES[type_id]


def status(type_id: str, stored: dict[str, dict | Value]) -> Status:
    return resolve(get_type(type_id).inputs, stored)


def run_design(type_id: str, stored: dict[str, dict | Value], profiles: list[str] | tuple[str, ...] = ()) -> DesignResult:
    t = get_type(type_id)
    st = resolve(t.inputs, stored)
    if not st.ready:
        raise NotReady(st)
    c = t.compute(st.values)
    from .. import TEMPLATES
    T = TEMPLATES[c.template_id] if c.template_id else t.template
    p = T.parse(c.params)
    ctx = guard.Ctx(v=st.values, r=c.results, p=p)
    pflags = t.profile_check(list(profiles), ctx) if t.profile_check else []   # first: it may record what it checked
    flags = guard.run_universal(t.id, ctx)
    flags += guard.from_template(T.checks(p))
    flags += guard.run_profiles(list(profiles), t.profile_parts(p)) + pflags
    merged: dict[str, guard.Flag] = {}
    for f in flags:                      # the same rule on several reaches: one flag, messages joined
        if f.id in merged:
            if f.message not in merged[f.id].message:
                merged[f.id].message += "; " + f.message
        else:
            merged[f.id] = f
    order = {"stop": 0, "warning": 1, "note": 2}
    flags = sorted(merged.values(), key=lambda f: order[f.level])
    labels = {i.id: i for i in t.inputs}
    inputs = [InputRecord(id=k, label=labels[k].label, unit=labels[k].unit, value=st.values[k],
                          source=st.sources[k].source, basis=st.sources[k].basis) for k in st.active if k in st.values]
    return DesignResult(design_type=t.id, level=t.level, template_id=T.id, params=p.model_dump(mode="json"),
                        summary=T.summary(p), heading=T.heading(p), inputs=inputs, steps=c.steps, results=c.results,
                        table=c.table, flags=flags, quantities=T.quantities(p))


def catalog() -> list[dict]:
    return [dict(id=t.id, title=t.title, level=t.level, description=t.description) for t in TYPES.values()]


# register the built-in types
from . import drafted, drain, floor_plan, road, road_with_drain  # noqa: E402,F401
