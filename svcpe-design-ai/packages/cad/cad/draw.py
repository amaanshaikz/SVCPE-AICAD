"""Thin drafting layer over ezdxf. Drawing units are metres. Templates only call these helpers,
so the firm's CAD standard (layers, colours, text and dimension styles, title block) lives in one place."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

import ezdxf
from ezdxf import bbox
from ezdxf.enums import TextEntityAlignment
from ezdxf.tools import pattern as ez_pattern

from .core import HATCH

# Firm layer standard: name -> (ACI colour, lineweight in 1/100 mm). Replace with the client's .dwt values.
LAYERS = {
    "S-OUTLINE": (7, 35),
    "S-HATCH": (8, 13),
    "S-REBAR": (1, 25),
    "S-GROUND": (32, 25),
    "A-DIMS": (1, 13),
    "A-TEXT": (7, 18),
    "A-LEADER": (5, 13),
    "A-TITLE": (7, 35),
    "A-GRID": (8, 9),
    "A-DOOR": (3, 18),
    "A-GLAZ": (4, 13),
}
FIRM = "Sri Venkateswara Consultancy for Planning & Engineering, Hyderabad"
_PATTERNS = set(ez_pattern.load().keys())


@dataclass
class Meta:
    project: str = ""
    drawing_title: str = "TYPICAL CROSS SECTION"
    drawing_no: str = "01"
    scale: str = "NTS"
    status: str = "DRAFT - FOR ENGINEER REVIEW"
    drawn_by: str = "SVCPE Design AI"
    approved_by: str = ""
    date: str = field(default_factory=lambda: date.today().strftime("%d/%m/%Y"))
    notes: list[str] = field(default_factory=list)


class Drafter:
    def __init__(self, text_height: float = 0.08, dim_decimals: int = 3):
        self.doc = ezdxf.new("R2018", setup=True)
        self.doc.units = ezdxf.units.M
        self.doc.header["$INSUNITS"] = 6
        self.doc.header["$MEASUREMENT"] = 1
        for name, (color, lw) in LAYERS.items():
            self.doc.layers.add(name, color=color, lineweight=lw)
        self.msp = self.doc.modelspace()
        self.th = text_height
        ds = self.doc.dimstyles.new("SVC")
        ds.dxf.dimtxt = text_height
        ds.dxf.dimasz = text_height * 0.8
        ds.dxf.dimexe = text_height * 0.4
        ds.dxf.dimexo = text_height * 0.3
        ds.dxf.dimgap = text_height * 0.3
        ds.dxf.dimdec = dim_decimals
        ds.dxf.dimtad = 1
        ds.dxf.dimzin = 0
        ds.dxf.dimdsep = ord(".")
        ds.dxf.dimclrd = 1
        ds.dxf.dimclre = 1
        ds.dxf.dimclrt = 1
        ds.dxf.dimtxsty = "OpenSans"
        ds.set_arrows(blk="ARCHTICK")

    # ---------- primitives ----------
    def poly(self, pts, material: str | None = None, layer: str = "S-OUTLINE", closed: bool = True, dashed: bool = False):
        attrs = {"layer": layer}
        if dashed:
            attrs.update(linetype="DASHED", ltscale=self.th * 0.5)
        self.msp.add_lwpolyline(pts, close=closed, dxfattribs=attrs)
        if material:
            pat, scale, color = HATCH[material]
            if pat not in _PATTERNS:
                pat = "ANSI31"
            h = self.msp.add_hatch(color=color, dxfattribs={"layer": "S-HATCH"})
            h.set_pattern_fill(pat, scale=scale * self.th / 0.08)
            h.paths.add_polyline_path(pts, is_closed=True)

    def rect(self, x1, y1, x2, y2, material: str | None = None, layer: str = "S-OUTLINE", dashed: bool = False):
        self.poly([(x1, y1), (x2, y1), (x2, y2), (x1, y2)], material, layer, dashed=dashed)

    def line(self, p1, p2, layer: str = "S-OUTLINE"):
        self.msp.add_line(p1, p2, dxfattribs={"layer": layer})

    def circle(self, c, r, layer: str = "S-REBAR", fill: bool = True):
        self.msp.add_circle(c, r, dxfattribs={"layer": layer})
        if fill:
            h = self.msp.add_hatch(color=1, dxfattribs={"layer": layer})
            h.paths.add_edge_path().add_arc(c, r, 0, 360)

    def arc(self, c, r, a1: float, a2: float, layer: str = "S-OUTLINE"):
        """Arc counter-clockwise from a1 to a2 (degrees)."""
        self.msp.add_arc(c, r, a1, a2, dxfattribs={"layer": layer})

    def filled(self, outer, holes=(), layer: str = "S-OUTLINE", color: int = 8):
        """A closed outline (with holes) filled solid, e.g. walls in plan."""
        for ring in (outer, *holes):
            self.msp.add_lwpolyline(ring, close=True, dxfattribs={"layer": layer})
        h = self.msp.add_hatch(color=color, dxfattribs={"layer": "S-HATCH"})
        h.paths.add_polyline_path(outer, is_closed=True, flags=1)
        for ring in holes:
            h.paths.add_polyline_path(ring, is_closed=True, flags=0)

    def text(self, x, y, s, h: float | None = None, align: str = "MIDDLE_CENTER", layer: str = "A-TEXT", rot: float = 0):
        t = self.msp.add_text(s, height=h or self.th, rotation=rot, dxfattribs={"layer": layer, "style": "OpenSans"})
        t.set_placement((x, y), align=TextEntityAlignment[align])
        return t

    def fit_text(self, x, y, s, box_w: float, box_h: float, h: float | None = None):
        """Centred text shrunk to fit inside a box."""
        h = min(h or self.th * 0.8, box_w * 0.9 / max(1, 0.6 * len(s)), box_h * 0.7)
        return self.text(x, y, s, h=h)

    def mtext(self, x, y, s, h: float | None = None, width: float | None = None, layer: str = "A-TEXT", attach: int = 1):
        m = self.msp.add_mtext(s, dxfattribs={"layer": layer, "char_height": h or self.th, "style": "OpenSans", "attachment_point": attach})
        m.set_location((x, y))
        if width:
            m.dxf.width = width
        return m

    # ---------- annotation ----------
    def dim_h(self, x1, x2, y_ref, y_dim, text: str | None = None):
        d = self.msp.add_linear_dim(base=(x1, y_dim), p1=(x1, y_ref), p2=(x2, y_ref), dimstyle="SVC",
                                    text=text if text is not None else "<>", dxfattribs={"layer": "A-DIMS"})
        d.render()

    def dim_v(self, y1, y2, x_ref, x_dim, text: str | None = None):
        d = self.msp.add_linear_dim(base=(x_dim, y1), p1=(x_ref, y1), p2=(x_ref, y2), angle=90, dimstyle="SVC",
                                    text=text if text is not None else "<>", dxfattribs={"layer": "A-DIMS"})
        d.render()

    def callout(self, px, py, tx, ty, s: str, side: str = "right"):
        """Leader from a point on the structure to a label."""
        self.msp.add_line((px, py), (tx, ty), dxfattribs={"layer": "A-LEADER"})
        self.circle((px, py), self.th * 0.12, layer="A-LEADER")
        if side == "right":
            self.msp.add_line((tx, ty), (tx + self.th * 0.6, ty), dxfattribs={"layer": "A-LEADER"})
            self.text(tx + self.th * 0.8, ty, s, align="MIDDLE_LEFT")
        else:
            self.msp.add_line((tx, ty), (tx - self.th * 0.6, ty), dxfattribs={"layer": "A-LEADER"})
            self.text(tx - self.th * 0.8, ty, s, align="MIDDLE_RIGHT")

    def ground(self, x1, x2, y, label: bool = True):
        self.line((x1, y), (x2, y), layer="S-GROUND")
        if label:
            for x, a in ((x1, "BOTTOM_LEFT"), (x2, "BOTTOM_RIGHT")):
                self.text(x, y + self.th * 0.3, "G.L.", align=a, layer="S-GROUND")
            # ground hatch ticks under both ends
            for x in (x1, x2 - self.th * 2.0):
                for i in range(5):
                    xx = x + i * self.th * 0.4
                    self.line((xx, y), (xx - self.th * 0.3, y - self.th * 0.3), layer="S-GROUND")

    # ---------- sheet ----------
    def extents(self, since: int = 0):
        """Bounding box (x1, y1, x2, y2) of the drawing, or of what was drawn after `count()` returned `since`."""
        ents = self.msp if not since else list(self.msp)[since:]
        e = bbox.extents(ents, fast=True)
        return e.extmin.x, e.extmin.y, e.extmax.x, e.extmax.y

    def count(self) -> int:
        return len(self.msp)

    def title_block(self, meta: Meta, heading: str):
        x1, y1, x2, y2 = self.extents()
        th = self.th
        w = max(x2 - x1, th * 60, len(heading) * th * 1.6 * 0.72 + th * 4)
        cx = (x1 + x2) / 2
        x1, x2 = cx - w / 2, cx + w / 2
        # heading under the drawing
        self.text(cx, y1 - th * 2.0, heading, h=th * 1.6, align="TOP_CENTER")
        y1 -= th * 4.5
        if meta.notes:
            self.mtext(x1, y1, "NOTES:\\P" + "\\P".join(f"{i}. {n}" for i, n in enumerate(meta.notes, 1)), h=th * 0.8, width=w)
            per_line = max(20, int(w / (th * 0.8 * 0.56)))          # characters that fit on one line of notes
            lines = sum(-(-(len(n) + 4) // per_line) for n in meta.notes)
            y1 -= th * (2.0 + 1.3 * lines)
        m = th * 2.5
        bx1, bx2, by2 = x1 - m, x2 + m, y2 + m
        tb_h = th * 6.0
        by1 = y1 - tb_h - th
        self.rect(bx1, by1, bx2, by2, layer="A-TITLE")
        self.rect(bx1 + th * 0.6, by1 + th * 0.6, bx2 - th * 0.6, by2 - th * 0.6, layer="A-TITLE")
        # title strip
        ty1, ty2 = by1 + th * 0.6, by1 + th * 0.6 + tb_h
        self.line((bx1 + th * 0.6, ty2), (bx2 - th * 0.6, ty2), layer="A-TITLE")
        W = (bx2 - bx1) - th * 1.2
        cols = [0.40, 0.22, 0.18, 0.20]
        xs = [bx1 + th * 0.6]
        for c in cols:
            xs.append(xs[-1] + W * c)
        for x in xs[1:-1]:
            self.line((x, ty1), (x, ty2), layer="A-TITLE")
        pad = th * 0.5
        self.mtext(xs[0] + pad, ty2 - pad, "PROJECT NAME:\\P" + (meta.project or "-"), h=th * 0.75, width=xs[1] - xs[0] - 2 * pad)
        self.mtext(xs[1] + pad, ty2 - pad, f"DRAWING NO. {meta.drawing_no}\\P{meta.drawing_title}", h=th * 0.85, width=xs[2] - xs[1] - 2 * pad)
        self.mtext(xs[2] + pad, ty2 - pad, FIRM, h=th * 0.7, width=xs[3] - xs[2] - 2 * pad)
        info = f"SCALE: {meta.scale}\\PDATE: {meta.date}\\PDRAWN: {meta.drawn_by}"
        if meta.approved_by:
            info += f"\\PAPPROVED: {meta.approved_by}"
        info += f"\\P{meta.status}"
        self.mtext(xs[3] + pad, ty2 - pad, info, h=th * 0.6, width=xs[4] - xs[3] - 2 * pad)
