"""A drafted drawing: drawn from the drawing language, stamped NOT ENGINEERED, no quantities."""
from __future__ import annotations

from .. import drafting as DR
from ..core import Check, QtyRow, Sheet, Template


class Drafted(Template):
    id = "drafted"
    title = "Drafted drawing (not engineered)"
    description = "A drawing drafted by the assistant from a description, in the drawing language; no calculations stand behind it."
    Params = DR.Drawing

    @classmethod
    def checks(cls, p: DR.Drawing) -> list[Check]:
        return [Check(level="error", param="entities", message=m) for m in DR.problems(p)]

    @classmethod
    def quantities(cls, p: DR.Drawing) -> list[QtyRow]:
        return []

    @classmethod
    def summary(cls, p: DR.Drawing) -> str:
        return f"{p.title.title()}: drafted drawing of {len(p.entities)} elements, not engineered."

    @classmethod
    def heading(cls, p: DR.Drawing) -> str:
        return p.heading.upper()

    @classmethod
    def sheets(cls, p: DR.Drawing) -> list[Sheet]:
        notes = list(p.notes) + ["NOT ENGINEERED: drafted from a description; no calculation or code check stands behind "
                                 "this drawing. Check every dimension before use."]
        return [Sheet(title=p.title.upper(), heading=cls.heading(p), text_height=p.th(), dim_decimals=3,
                      draw=lambda d: DR.draw(d, p), notes=notes)]

    @classmethod
    def draw(cls, d, p: DR.Drawing, x0: float = 0.0, y0: float = 0.0) -> None:
        DR.draw(d, p)
