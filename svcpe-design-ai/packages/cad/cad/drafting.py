"""Drawing language for drafted designs: what the assistant draws for work no engineered type covers yet
(a culvert sketch, a compound wall, a site layout). Primitives in metres, checked for sound geometry before
drawing. A drafted drawing carries a NOT ENGINEERED stamp: no calculation or code check stands behind it."""
from __future__ import annotations

import math
from typing import Annotated, Literal, Union

from pydantic import BaseModel, Field, field_validator, model_validator

from .core import Material

Pt = tuple[float, float]
Layer = Literal["outline", "hidden", "centre", "ground", "text", "dims", "hatch", "rebar"]
LAYER_MAP = {"outline": "S-OUTLINE", "hidden": "S-OUTLINE", "centre": "A-GRID", "ground": "S-GROUND", "text": "A-TEXT",
             "dims": "A-DIMS", "hatch": "S-HATCH", "rebar": "S-REBAR"}
MAX_EXTENT_M = 5000.0
MAX_ENTITIES = 4000


def _finite(*vals: float) -> None:
    for v in vals:
        if not math.isfinite(v) or abs(v) > MAX_EXTENT_M:
            raise ValueError(f"coordinate {v} is not a finite number within {MAX_EXTENT_M:g} m")


class Line(BaseModel):
    type: Literal["line"]
    a: Pt
    b: Pt
    layer: Layer = "outline"

    @model_validator(mode="after")
    def _ok(self):
        _finite(*self.a, *self.b)
        if math.dist(self.a, self.b) < 1e-6:
            raise ValueError("line of zero length")
        return self


class Polyline(BaseModel):
    type: Literal["polyline"]
    points: list[Pt] = Field(min_length=2)
    closed: bool = False
    layer: Layer = "outline"
    material: Material | None = Field(None, description="Hatch a closed outline with this material")

    @model_validator(mode="after")
    def _ok(self):
        for p in self.points:
            _finite(*p)
        if self.material and not self.closed:
            raise ValueError("only a closed polyline can be hatched")
        if self.closed and len(self.points) < 3:
            raise ValueError("a closed polyline needs at least 3 points")
        if self.closed and _area(self.points) < 1e-6:
            raise ValueError("closed polyline encloses no area")
        return self


class Rect(BaseModel):
    type: Literal["rect"]
    x1: float
    y1: float
    x2: float
    y2: float
    layer: Layer = "outline"
    material: Material | None = None

    @model_validator(mode="after")
    def _ok(self):
        _finite(self.x1, self.y1, self.x2, self.y2)
        if abs(self.x2 - self.x1) < 1e-6 or abs(self.y2 - self.y1) < 1e-6:
            raise ValueError("rectangle of zero width or height")
        return self


class Circle(BaseModel):
    type: Literal["circle"]
    c: Pt
    r: float = Field(gt=0, le=MAX_EXTENT_M)
    layer: Layer = "outline"

    @model_validator(mode="after")
    def _ok(self):
        _finite(*self.c)
        return self


class Arc(BaseModel):
    type: Literal["arc"]
    c: Pt
    r: float = Field(gt=0, le=MAX_EXTENT_M)
    a1: float = Field(description="Start angle, degrees counter-clockwise from +x")
    a2: float
    layer: Layer = "outline"

    @model_validator(mode="after")
    def _ok(self):
        _finite(*self.c)
        return self


class Text(BaseModel):
    type: Literal["text"]
    at: Pt
    text: str = Field(min_length=1, max_length=200)
    h: float | None = Field(None, gt=0, le=50, description="Height in metres; default the drawing's text height")
    align: Literal["left", "centre", "right"] = "centre"
    rot: float = 0

    @model_validator(mode="after")
    def _ok(self):
        _finite(*self.at)
        return self


class Dim(BaseModel):
    type: Literal["dim"]
    a: Pt
    b: Pt
    direction: Literal["horizontal", "vertical"]
    offset: float = Field(description="Distance of the dimension line from the points (negative: below / left)")
    text: str | None = Field(None, description="Override text; default the measured length")

    @model_validator(mode="after")
    def _ok(self):
        _finite(*self.a, *self.b, self.offset)
        d = abs(self.b[0] - self.a[0]) if self.direction == "horizontal" else abs(self.b[1] - self.a[1])
        if d < 1e-6:
            raise ValueError("dimension of zero length")
        return self


class Leader(BaseModel):
    type: Literal["leader"]
    at: Pt
    to: Pt
    text: str = Field(min_length=1, max_length=200)

    @model_validator(mode="after")
    def _ok(self):
        _finite(*self.at, *self.to)
        return self


Entity = Annotated[Union[Line, Polyline, Rect, Circle, Arc, Text, Dim, Leader], Field(discriminator="type")]


class Drawing(BaseModel):
    title: str = Field(min_length=1, max_length=80, description="Drawing title for the title block, e.g. 'GENERAL ARRANGEMENT'")
    heading: str = Field(min_length=1, max_length=160, description="Heading under the drawing")
    notes: list[str] = Field(default_factory=list, max_length=20)
    text_height: float | None = Field(None, gt=0, le=10)
    entities: list[Entity] = Field(min_length=1, max_length=MAX_ENTITIES)

    @field_validator("notes")
    @classmethod
    def _notes(cls, v):
        return [n[:240] for n in v]

    def extents(self) -> tuple[float, float, float, float]:
        xs, ys = [], []
        for e in self.entities:
            for p in _points(e):
                xs.append(p[0])
                ys.append(p[1])
        return min(xs), min(ys), max(xs), max(ys)

    def th(self) -> float:
        if self.text_height:
            return self.text_height
        x1, y1, x2, y2 = self.extents()
        return min(0.5, max(0.03, max(x2 - x1, y2 - y1) / 60))


def _area(pts: list[Pt]) -> float:
    return abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(pts, pts[1:] + pts[:1]))) / 2


def _points(e) -> list[Pt]:
    if isinstance(e, (Line, Dim)):
        return [e.a, e.b]
    if isinstance(e, Polyline):
        return list(e.points)
    if isinstance(e, Rect):
        return [(e.x1, e.y1), (e.x2, e.y2)]
    if isinstance(e, (Circle, Arc)):
        return [(e.c[0] - e.r, e.c[1] - e.r), (e.c[0] + e.r, e.c[1] + e.r)]
    if isinstance(e, Text):
        return [e.at]
    if isinstance(e, Leader):
        return [e.at, e.to]
    return []


def problems(dr: Drawing) -> list[str]:
    """Checks beyond each entity's own: things that make a drawing unreadable rather than invalid."""
    out = []
    x1, y1, x2, y2 = dr.extents()
    if max(x2 - x1, y2 - y1) < 0.01:
        out.append("The drawing is smaller than 10 mm overall")
    geo = [e for e in dr.entities if not isinstance(e, (Text, Dim, Leader))]
    if not geo:
        out.append("The drawing has only text and dimensions, no geometry")
    seen = set()
    for e in dr.entities:
        k = e.model_dump_json()
        if k in seen:
            out.append("Entities repeat exactly (drawn twice)")
            break
        seen.add(k)
    return out


def draw(d, dr: Drawing) -> None:
    for e in dr.entities:
        L = LAYER_MAP[getattr(e, "layer", "outline")]
        if isinstance(e, Line):
            if e.layer == "hidden":
                d.poly([e.a, e.b], layer=L, closed=False, dashed=True)
            else:
                d.line(e.a, e.b, layer=L)
        elif isinstance(e, Polyline):
            d.poly(list(e.points), e.material, layer=L, closed=e.closed, dashed=e.layer == "hidden")
        elif isinstance(e, Rect):
            d.rect(min(e.x1, e.x2), min(e.y1, e.y2), max(e.x1, e.x2), max(e.y1, e.y2), e.material, layer=L,
                   dashed=e.layer == "hidden")
        elif isinstance(e, Circle):
            d.circle(e.c, e.r, layer=L, fill=False)
        elif isinstance(e, Arc):
            d.arc(e.c, e.r, e.a1, e.a2, layer=L)
        elif isinstance(e, Text):
            d.text(e.at[0], e.at[1], e.text, h=e.h, rot=e.rot,
                   align={"left": "MIDDLE_LEFT", "centre": "MIDDLE_CENTER", "right": "MIDDLE_RIGHT"}[e.align])
        elif isinstance(e, Dim):
            if e.direction == "horizontal":
                y = min(e.a[1], e.b[1]) if e.offset < 0 else max(e.a[1], e.b[1])
                d.dim_h(e.a[0], e.b[0], y, y + e.offset, e.text)
            else:
                x = min(e.a[0], e.b[0]) if e.offset < 0 else max(e.a[0], e.b[0])
                d.dim_v(e.a[1], e.b[1], x, x + e.offset, e.text)
        elif isinstance(e, Leader):
            d.callout(e.at[0], e.at[1], e.to[0], e.to[1], e.text, side="right" if e.to[0] >= e.at[0] else "left")
    stamp(d)


def stamp(d) -> None:
    """NOT ENGINEERED stamp at the top left of what is drawn."""
    x1, y1, x2, y2 = d.extents()
    th = d.th
    w, h = th * 30, th * 3.2
    bx, by = x1, y2 + th * 2
    d.rect(bx, by, bx + w, by + h, layer="S-REBAR")
    d.rect(bx + th * 0.25, by + th * 0.25, bx + w - th * 0.25, by + h - th * 0.25, layer="S-REBAR")
    d.text(bx + w / 2, by + h * 0.64, "NOT ENGINEERED", h=th * 1.2, layer="S-REBAR")
    d.text(bx + w / 2, by + h * 0.25, "DRAFTED FROM A DESCRIPTION - CHECK EVERY DIMENSION", h=th * 0.55, layer="S-REBAR")
