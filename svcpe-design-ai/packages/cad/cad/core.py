"""Shared building blocks: materials, layers, quantity rows, checks, and the Template base class."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, ClassVar, Literal

from pydantic import BaseModel, Field

Material = Literal[
    "concrete",        # M20-M30 / CC 1:2:4 pavement or RCC
    "lean_concrete",   # PCC M10 / M15 / CC 1:3:6
    "bituminous",      # BC, DBM, SDBC
    "granular",        # GSB, WMM
    "sand",            # sand filling / cushion
    "stone_chips",     # HBG stone chips
    "gravel",          # gravel shoulders
    "earth",           # earthen shoulders, backfill
    "masonry",         # brick / stone masonry
]

# hatch pattern, pattern scale (drawing units are metres), ACI colour
HATCH: dict[str, tuple[str, float, int]] = {
    # pattern units are mm (ISO); these scales suit a text height of 0.08 m and are scaled with it
    "concrete": ("AR-CONC", 0.00030, 8),
    "lean_concrete": ("AR-CONC", 0.00050, 9),
    "bituminous": ("ANSI37", 0.00600, 250),
    "granular": ("GRAVEL", 0.0035, 33),
    "sand": ("AR-SAND", 0.00060, 42),
    "stone_chips": ("GRAVEL", 0.0025, 252),
    "gravel": ("GRAVEL", 0.0030, 32),
    "earth": ("EARTH", 0.00600, 34),
    "masonry": ("AR-B816", 0.00030, 31),
}


class Layer(BaseModel):
    """One horizontal layer of a section, listed top to bottom."""
    name: str = Field(description="Label used on the drawing and in quantities, e.g. 'M30 PCC pavement', 'PCC M10', 'GSB Gr-VI'")
    material: Material
    thickness_mm: float = Field(gt=0, le=1000)
    extra_width_m: float = Field(0, ge=0, le=2, description="Total extra width beyond the base width (e.g. 0.10 for a 4.10 m PCC under a 4.00 m road)")


class QtyRow(BaseModel):
    item: str
    nos: float = 1
    length_m: float | None = None
    breadth_m: float | None = None
    depth_m: float | None = None
    qty: float
    unit: Literal["cum", "sqm", "rmt", "nos", "kg"]
    note: str = ""


class Check(BaseModel):
    level: Literal["error", "warning", "info"]
    param: str
    message: str
    source: str = ""


def r3(x: float) -> float:
    return round(x + 1e-12, 3)


def row(item: str, unit: str, nos: float = 1, L: float | None = None, B: float | None = None,
        D: float | None = None, qty: float | None = None, note: str = "") -> QtyRow:
    if qty is None:
        qty = nos
        for v in (L, B, D):
            if v is not None:
                qty *= v
    return QtyRow(item=item, nos=nos, length_m=L, breadth_m=B, depth_m=D, qty=r3(qty), unit=unit, note=note)


@dataclass
class Sheet:
    """One drawing of a set: what goes in the title block, and how to draw it."""
    title: str                         # drawing title in the title block, e.g. "LONGITUDINAL SECTION"
    heading: str                       # heading under the drawing
    draw: Callable[[Any], None]        # draws onto a cad.draw.Drafter
    text_height: float
    dim_decimals: int = 3
    notes: list[str] = field(default_factory=list)
    scale: str = "NTS"


class Template:
    """A parametric structure. Subclasses set id/title/Params and implement quantities() and draw()."""
    id: ClassVar[str]
    title: ClassVar[str]
    description: ClassVar[str]
    Params: ClassVar[type[BaseModel]]

    @classmethod
    def parse(cls, params: dict | BaseModel) -> BaseModel:
        return params if isinstance(params, cls.Params) else cls.Params.model_validate(params)

    @classmethod
    def checks(cls, p: BaseModel) -> list[Check]:
        """Geometry sanity checks that are always true (not firm rules)."""
        return []

    @classmethod
    def quantities(cls, p: BaseModel) -> list[QtyRow]:
        raise NotImplementedError

    @classmethod
    def draw(cls, d, p: BaseModel, x0: float = 0.0, y0: float = 0.0) -> None:
        """Draw onto a cad.draw.Drafter at origin (x0, y0) = centre line at ground level."""
        raise NotImplementedError

    @classmethod
    def sheets(cls, p: BaseModel) -> list[Sheet] | None:
        """Templates with more than one drawing return their sheets; None means one sheet drawn by draw()."""
        return None

    @classmethod
    def summary(cls, p: BaseModel) -> str:
        return cls.title
