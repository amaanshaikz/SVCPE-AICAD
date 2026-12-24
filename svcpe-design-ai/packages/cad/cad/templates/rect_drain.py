"""Rectangular open drain (optionally covered at road crossings): PCC, CC or RCC walls on a layered base."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from ..core import Check, Layer, Material, QtyRow, Template, row


class CoverSlab(BaseModel):
    name: str = "RCC M30 cover slab"
    material: Material = "concrete"
    thickness_mm: float = Field(150, gt=0, le=500)
    covered_length_m: float = Field(0, ge=0, description="Total covered length, e.g. 4 road crossings x 6 m = 24")
    crossings: int = Field(0, ge=0, description="Number of road crossings (for the note)")
    steel_kg_per_cum: float = Field(0, ge=0, le=250)


class Coping(BaseModel):
    name: str = "CC 1:2:4 coping"
    material: Material = "concrete"
    thickness_mm: float = Field(75, gt=0, le=300)


class BedCoat(BaseModel):
    name: str = "CC 1:2:4 wearing coat on bed"
    material: Material = "concrete"
    thickness_mm: float = Field(50, gt=0, le=200)


class Plaster(BaseModel):
    name: str = "12 mm CM 1:6 plaster"
    faces: Literal["inner", "both"] = "inner"


class Rebar(BaseModel):
    bar: str = Field("Y10", description="Bar mark, e.g. Y10")
    spacing_mm: float = Field(300, gt=50, le=450)
    cover_mm: float = Field(40, ge=20, le=75)


class DrainParams(BaseModel):
    clear_width_mm: float = Field(gt=0, le=5000)
    wall_height_mm: float = Field(gt=0, le=5000, description="Wall height above the top of the base slab")
    wall_thickness_mm: float = Field(gt=0, le=1000)
    wall_name: str = "PCC M15 side walls"
    wall_material: Material = "lean_concrete"
    base_layers: list[Layer] = Field(min_length=1, description="Top to bottom: base slab, PCC, bedding")
    top_above_gl_mm: float = Field(0, ge=0, le=1000, description="Wall top above ground level")
    freeboard_mm: float = Field(0, ge=0, le=1000)
    benching_mm: float = Field(0, ge=0, le=200, description="Average thickness of V-benching on the bed")
    benching_name: str = "PCC M15 benching"
    coping: Coping | None = None
    bed_coat: BedCoat | None = None
    plaster: Plaster | None = None
    rebar: Rebar | None = None
    cover_slab: CoverSlab | None = None
    excavation_width_m: float | None = Field(None, gt=0)
    excavation_depth_mm: float | None = Field(None, ge=0)
    length_m: float = Field(100, gt=0, le=100000)
    nominal_name: str | None = Field(None, description="Name used in the drawing title, e.g. '0.45 x 0.45 m drain'")
    wall_height_label: str | None = Field(None, description="Text for the wall height dimension when it varies, e.g. '0.45 TO 0.60 (VARIES)'")

    @property
    def overall_width_mm(self) -> float:
        return self.clear_width_mm + 2 * self.wall_thickness_mm


def _base_width(p: DrainParams, L: Layer) -> float:
    return p.overall_width_mm / 1000 + L.extra_width_m


class RectDrain(Template):
    id = "rect_drain"
    title = "Rectangular drain"
    description = ("Rectangular open drain with PCC/CC/RCC side walls on a layered base (base slab, PCC, sand or stone chips), "
                   "optional coping, bed wearing coat, V-benching, plaster, reinforcement, and RCC cover slabs at road crossings.")
    Params = DrainParams

    @classmethod
    def checks(cls, p: DrainParams) -> list[Check]:
        out: list[Check] = []
        if p.freeboard_mm >= p.wall_height_mm:
            out.append(Check(level="error", param="freeboard_mm", message="Freeboard must be less than the wall height"))
        if p.rebar and p.wall_material != "concrete":
            out.append(Check(level="warning", param="rebar", message="Reinforcement is set but the walls are not RCC"))
        if p.cover_slab and p.cover_slab.covered_length_m > p.length_m:
            out.append(Check(level="error", param="cover_slab.covered_length_m", message="Covered length is longer than the drain"))
        return out

    @classmethod
    def quantities(cls, p: DrainParams) -> list[QtyRow]:
        Lm = p.length_m
        ow = p.overall_width_mm / 1000
        base_t = sum(L.thickness_mm for L in p.base_layers)
        rows: list[QtyRow] = []
        exc_d = p.excavation_depth_mm if p.excavation_depth_mm is not None else max(0.0, base_t + p.wall_height_mm - p.top_above_gl_mm)
        exc_w = p.excavation_width_m or max([ow] + [_base_width(p, L) for L in p.base_layers])
        if exc_d > 0:
            rows.append(row("Earthwork excavation", "cum", 1, Lm, exc_w, exc_d / 1000))
        for L in reversed(p.base_layers):   # bottom-up, the order it is built
            rows.append(row(L.name, "cum", 1, Lm, _base_width(p, L), L.thickness_mm / 1000))
        if p.benching_mm:
            rows.append(row(p.benching_name, "cum", 2, Lm, p.clear_width_mm / 2000, p.benching_mm / 1000))
        if p.bed_coat:
            rows.append(row(p.bed_coat.name, "cum", 1, Lm, p.clear_width_mm / 1000, p.bed_coat.thickness_mm / 1000))
        rows.append(row(p.wall_name, "cum", 2, Lm, p.wall_thickness_mm / 1000, p.wall_height_mm / 1000))
        if p.coping:
            rows.append(row(p.coping.name, "cum", 2, Lm, p.wall_thickness_mm / 1000, p.coping.thickness_mm / 1000))
        if p.plaster:
            faces = 2 if p.plaster.faces == "inner" else 4
            rows.append(row(p.plaster.name, "sqm", faces, Lm, D=p.wall_height_mm / 1000))
        if p.cover_slab and p.cover_slab.covered_length_m:
            c = p.cover_slab
            vol = c.covered_length_m * ow * c.thickness_mm / 1000
            rows.append(row(c.name, "cum", 1, c.covered_length_m, ow, c.thickness_mm / 1000,
                            note=(f"{c.crossings} road crossing" + ("s" if c.crossings > 1 else "")) if c.crossings else ""))
            if c.steel_kg_per_cum:
                rows.append(row("HYSD steel for cover slab", "kg", qty=vol * c.steel_kg_per_cum, note=f"@ {c.steel_kg_per_cum:g} kg/cum"))
        return rows

    @classmethod
    def summary(cls, p: DrainParams) -> str:
        s = (f"Drain {p.clear_width_mm / 1000:.2f} x {p.wall_height_mm / 1000:.2f} m clear, {p.wall_name} {p.wall_thickness_mm:g} thk, "
             f"overall {p.overall_width_mm / 1000:.2f} m; base " + " / ".join(f"{L.name} {L.thickness_mm:g}" for L in p.base_layers))
        if p.cover_slab:
            s += f"; {p.cover_slab.name} {p.cover_slab.thickness_mm:g} at crossings"
        return s

    @classmethod
    def heading(cls, p: DrainParams) -> str:
        if p.nominal_name:
            return f"{p.nominal_name.upper()} - SECTION"
        return f"{p.clear_width_mm / 1000:.2f} x {p.wall_height_mm / 1000:.2f} m DRAIN SECTION"

    @classmethod
    def draw(cls, d, p: DrainParams, x0: float = 0.0, y0: float = 0.0) -> None:
        th = d.th
        X = lambda x: x0 + x
        Y = lambda mm: y0 + mm / 1000
        cw, t, h = p.clear_width_mm / 1000, p.wall_thickness_mm / 1000, p.wall_height_mm
        ow = cw + 2 * t
        top = p.top_above_gl_mm
        yb = top - h                       # top of base slab (mm above GL)
        labels: list[tuple[float, float, str]] = []

        # walls
        for a, b in ((-ow / 2, -cw / 2), (cw / 2, ow / 2)):
            d.rect(X(a), Y(yb), X(b), Y(top), p.wall_material)
        labels.append((X(cw / 2 + t / 2), Y(yb + h * 0.7), f"{p.wall_name} - {p.wall_thickness_mm:g} mm thk"))
        if p.coping:
            for a, b in ((-ow / 2, -cw / 2), (cw / 2, ow / 2)):
                d.rect(X(a), Y(top), X(b), Y(top + p.coping.thickness_mm), p.coping.material)
            labels.append((X(cw / 2 + t / 2), Y(top + p.coping.thickness_mm / 2), f"{p.coping.name} - {p.coping.thickness_mm:g} mm"))

        # base layers
        y = yb
        for L in p.base_layers:
            w = _base_width(p, L)
            d.rect(X(-w / 2), Y(y - L.thickness_mm), X(w / 2), Y(y), L.material)
            labels.append((X(w / 2 - 0.08 * w), Y(y - L.thickness_mm / 2), f"{L.name} - {L.thickness_mm:g} mm thk"))
            d.dim_v(Y(y - L.thickness_mm), Y(y), X(-w / 2), X(-ow / 2) - th * 2.5, f"{L.thickness_mm / 1000:.2f}")
            y -= L.thickness_mm
        bottom = y

        # bed: wearing coat and V-benching
        yb2 = yb
        if p.bed_coat:
            d.rect(X(-cw / 2), Y(yb), X(cw / 2), Y(yb + p.bed_coat.thickness_mm), p.bed_coat.material)
            labels.append((X(-cw * 0.2), Y(yb + p.bed_coat.thickness_mm / 2), f"{p.bed_coat.name} - {p.bed_coat.thickness_mm:g} mm"))
            yb2 += p.bed_coat.thickness_mm
        if p.benching_mm:
            e = 2 * p.benching_mm
            d.poly([(X(-cw / 2), Y(yb2)), (X(-cw / 2), Y(yb2 + e)), (X(0), Y(yb2)), (X(cw / 2), Y(yb2 + e)), (X(cw / 2), Y(yb2))], p.wall_material)
            labels.append((X(-cw / 4), Y(yb2 + e / 4), f"{p.benching_name} - {p.benching_mm:g} mm avg (V)"))

        # freeboard line
        if p.freeboard_mm:
            yf = top - p.freeboard_mm
            d.line((X(-cw / 2), Y(yf)), (X(cw / 2), Y(yf)), layer="A-LEADER")
            d.dim_v(Y(yf), Y(top), X(cw / 2), X(cw / 2) - th * 1.5, f"{p.freeboard_mm / 1000:.2f} F.B.")

        # reinforcement (RCC): bars along the inner face of the walls and the bottom of the base slab
        if p.rebar:
            r = p.rebar
            c, s = r.cover_mm / 1000, r.spacing_mm / 1000
            yy = yb + r.cover_mm  # heights are in mm, spacing too (X is metres, Y takes mm)
            while yy <= top - r.cover_mm:
                for x in (-cw / 2 - c, cw / 2 + c, -ow / 2 + c, ow / 2 - c):
                    d.circle((X(x), Y(yy)), th * 0.12)
                yy += r.spacing_mm
            slab_t = p.base_layers[0].thickness_mm
            n = max(2, int((ow - 2 * c) / s) + 1)
            for i in range(n):
                d.circle((X(-ow / 2 + c + i * (ow - 2 * c) / (n - 1)), Y(yb - slab_t) + c), th * 0.12)
            labels.append((X(-ow / 2 + c), Y(top - h * 0.4), f"{r.bar} @ {r.spacing_mm:g} c/c both faces, cover {r.cover_mm:g}"))

        if p.cover_slab:
            c = p.cover_slab
            d.rect(X(-ow / 2), Y(top), X(ow / 2), Y(top + c.thickness_mm), dashed=True)
            n = f" ({c.crossings} nos x {c.covered_length_m / c.crossings:.1f} m)" if c.crossings else ""
            labels.append((X(-ow * 0.25), Y(top + c.thickness_mm / 2), f"{c.name} - {c.thickness_mm:g} mm at road crossings{n}"))

        if p.plaster:
            labels.append((X(-cw / 2) + th * 0.05, Y(top - h * 0.5), f"{p.plaster.name} ({p.plaster.faces} faces)"))

        # ground line
        g = ow / 2 + max(0.4, ow * 0.4)
        for sx in (-1, 1):
            d.line((X(sx * ow / 2), Y(0)), (X(sx * g), Y(0)), layer="S-GROUND")
            d.text(X(sx * g), Y(0) + th * 0.3, "G.L.", align="BOTTOM_RIGHT" if sx > 0 else "BOTTOM_LEFT", layer="S-GROUND")

        # dimensions
        ytop = top + max(p.coping.thickness_mm if p.coping else 0, p.cover_slab.thickness_mm if p.cover_slab else 0)
        yd = Y(ytop) + th * 2.0
        d.dim_h(X(-ow / 2), X(-cw / 2), Y(ytop), yd, f"{t:.2f}")
        d.dim_h(X(cw / 2), X(ow / 2), Y(ytop), yd, f"{t:.2f}")
        d.dim_h(X(-cw / 2), X(cw / 2), Y(yb + h * 0.55), Y(yb + h * 0.55), f"{cw:.2f}")
        d.dim_v(Y(yb), Y(top), X(-ow / 2), X(-ow / 2) - th * 5.0, p.wall_height_label or f"{h / 1000:.3f}")
        wmax = max([ow] + [_base_width(p, L) for L in p.base_layers])
        d.dim_h(X(-wmax / 2), X(wmax / 2), Y(bottom), Y(bottom) - th * 2.5, f"{ow:.2f}" if abs(wmax - ow) < 1e-9 else f"{wmax:.2f}")
        if top > 0:
            d.dim_v(Y(0), Y(top), X(ow / 2), X(ow / 2) + th * 1.5, f"{top / 1000:.3f}")

        tx = X(ow / 2) + max(0.5, ow * 0.45) + th * 2
        ty = Y(ytop) + th * 1.2
        for i, (px, py, s) in enumerate(sorted(labels, key=lambda t: -t[1])):
            d.callout(px, py, tx, ty - i * th * 1.5, s)
