"""Drafted designs: for work no engineered type covers yet. The assistant drafts the drawing in the drawing
language from the engineer's description; the app checks its geometry and draws it with a NOT ENGINEERED stamp.
Nothing is calculated, and there are no quantities."""
from __future__ import annotations

from typing import Any

from .. import guard
from ..calc.sheet import Step
from ..inputs import Input
from ..templates.drafted import Drafted
from . import Computed, DesignType, register

TYPE_ID = "drafted"

INPUTS: list[Input] = [
    Input(id="description", label="What is drawn", group="Drawing", kind="text", tier="required",
          help="The engineer's description the drawing follows, with the dimensions they gave."),
    Input(id="drawing", label="Drawing", group="Drawing", kind="drawing", tier="required",
          help="Drawing-language elements in metres (drafted by the assistant)."),
]


def compute(v: dict[str, Any]) -> Computed:
    dr = v["drawing"]
    n = len(dr["entities"])
    kinds: dict[str, int] = {}
    for e in dr["entities"]:
        kinds[e["type"]] = kinds.get(e["type"], 0) + 1
    steps = [Step(title="Drafted drawing", working=f"From the description: {v['description']}",
                  result=f"{n} elements (" + ", ".join(f"{c} {k}" for k, c in sorted(kinds.items())) + "); geometry checked; "
                         "no calculation")]
    return Computed(params=dr, steps=steps, results={"entities": n}, table=[("Elements", str(n)), ("Engineered", "no")])


guard.universal(TYPE_ID, "not_engineered", "warning",
                "Drafted from a description: no calculation or code check stands behind this drawing. Check every "
                "dimension and detail before it is used.", "drafted designs")(lambda c: True)

register(DesignType(
    id=TYPE_ID, title="Drafted drawing (not engineered)", template=Drafted, inputs=INPUTS, compute=compute, level="drafted",
    description=("For work no engineered type covers (culvert, compound wall, retaining wall, site layout, details): the "
                 "assistant drafts the drawing in the drawing language from the engineer's description and dimensions. "
                 "Stamped NOT ENGINEERED; no calculations or quantities. Use draft_drawing."),
    profile_parts=lambda p: [],
))
