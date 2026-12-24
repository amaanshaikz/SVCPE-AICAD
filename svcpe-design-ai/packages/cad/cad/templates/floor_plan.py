"""Building floor plans: site plan and one plan per floor (walls, doors, windows, room names and clear sizes,
grid and overall dimensions, door and window schedule). The layout comes worked out from cad.calc.plan."""
from __future__ import annotations

import math
from typing import Literal

from pydantic import BaseModel, Field
from shapely.geometry import box

from ..calc import plan as PL
from ..core import Check, QtyRow, Sheet, Template, row

FLOOR_NAMES = ["GROUND", "FIRST", "SECOND", "THIRD", "FOURTH", "FIFTH", "SIXTH", "SEVENTH", "EIGHTH", "NINTH"]


def floor_name(f: int) -> str:
    return (FLOOR_NAMES[f] if 0 <= f < len(FLOOR_NAMES) else f"FLOOR {f}") + " FLOOR"


class PlanRoom(BaseModel):
    name: str
    kind: str
    floor: int = Field(ge=0)
    x: float
    y: float
    w: float = Field(gt=0)
    d: float = Field(gt=0)
    clear_w: float = 0
    clear_d: float = 0


class PlanOpening(BaseModel):
    floor: int
    kind: Literal["main_door", "door", "opening", "window", "ventilator"]
    p1: tuple[float, float]
    p2: tuple[float, float]
    wall_mm: float
    into: tuple[float, float] = (0.0, 0.0)
    room: str = ""
    to: str = ""
    height_m: float = 0.0

    @property
    def width(self) -> float:
        return math.dist(self.p1, self.p2)


class FloorPlanParams(BaseModel):
    title: str = Field("RESIDENTIAL BUILDING", description="What the building is, for the drawing headings")
    plot_width_m: float = Field(gt=0, description="Along the road")
    plot_depth_m: float = Field(gt=0, description="Away from the road")
    setback_front_m: float = Field(ge=0)
    setback_rear_m: float = Field(ge=0)
    setback_left_m: float = Field(ge=0)
    setback_right_m: float = Field(ge=0)
    road_width_m: float | None = None
    front_faces: Literal["north", "south", "east", "west"] | None = None
    floor_height_m: float = Field(gt=0, description="Floor to floor")
    t_ext_mm: float = Field(gt=0)
    t_int_mm: float = Field(gt=0)
    door_h_m: float = Field(gt=0)
    rooms: list[PlanRoom] = Field(min_length=1)
    openings: list[PlanOpening] = []

    def floors(self) -> list[int]:
        return sorted({r.floor for r in self.rooms})

    def as_rooms(self) -> list[PL.Room]:
        return [PL.Room(r.name, r.kind, r.floor, r.x, r.y, r.w, r.d) for r in self.rooms]

    def envelope(self):
        return box(self.setback_left_m, self.setback_front_m, self.plot_width_m - self.setback_right_m,
                   self.plot_depth_m - self.setback_rear_m)


def _rules(p: FloorPlanParams) -> PL.Rules:
    return PL.Rules(p.t_ext_mm, p.t_int_mm, 0, 0, 0, p.door_h_m, 0, 0)


def areas(p: FloorPlanParams) -> dict:
    rooms = p.as_rooms()
    per = {f: PL.built_up(PL.footprint(rooms, f), p.t_ext_mm) for f in p.floors()}
    total = sum(per.values())
    plot = p.plot_width_m * p.plot_depth_m
    return dict(plot=plot, per_floor=per, total=total, coverage=per.get(min(per), 0) / plot * 100, far=total / plot,
                carpet=sum(r.clear_w * r.clear_d for r in p.rooms))


def marks(p: FloorPlanParams) -> tuple[list[str], list[tuple[str, str, float, float, int]]]:
    """A mark for each opening (MD, D, D1, W, W1, V ...) and the schedule (mark, what, width, height, count)."""
    sizes: dict[tuple, str] = {}
    counters: dict[str, int] = {}
    out, sched = [], {}
    for o in p.openings:
        h = p.door_h_m if o.kind in ("main_door", "door", "opening") else o.height_m
        base = {"main_door": "MD", "door": "D", "opening": "O", "window": "W", "ventilator": "V"}[o.kind]
        key = (base, round(o.width, 2), round(h, 2))
        if key not in sizes:
            n = counters.get(base, 0)
            counters[base] = n + 1
            sizes[key] = base + (str(n) if n else "")
        m = sizes[key]
        out.append(m)
        what = {"MD": "Main door", "D": "Door", "O": "Opening (no shutter)", "W": "Window", "V": "Ventilator"}[base]
        s = sched.setdefault(m, [m, what, key[1], key[2], 0])
        s[4] += 1
    return out, [tuple(v) for v in sched.values()]


class FloorPlan(Template):
    id = "floor_plan"
    title = "Building floor plans"
    description = "Site plan and floor plans of a building: walls, doors, windows, room sizes, dimensions and area statement."
    Params = FloorPlanParams

    @classmethod
    def checks(cls, p: FloorPlanParams) -> list[Check]:
        out = []
        if p.setback_left_m + p.setback_right_m >= p.plot_width_m or p.setback_front_m + p.setback_rear_m >= p.plot_depth_m:
            out.append(Check(level="error", param="setbacks", message="The setbacks leave no buildable area"))
        return out

    @classmethod
    def quantities(cls, p: FloorPlanParams) -> list[QtyRow]:
        rooms = p.as_rooms()
        H = p.floor_height_m
        L_o = L_i = 0.0
        for f in p.floors():
            o, i = PL.wall_lengths(rooms, f)
            L_o, L_i = L_o + o, L_i + i
        ded_o = sum(o.width * (p.door_h_m if "door" in o.kind or o.kind == "opening" else o.height_m)
                    for o in p.openings if abs(o.wall_mm - p.t_ext_mm) < 1e-6 and o.to == "outside")
        ded_i = sum(o.width * p.door_h_m for o in p.openings if o.to != "outside")
        n_note = "slab and beam depths not deducted; deduct per the structural design"
        rows = [row(f"Masonry in outside walls {p.t_ext_mm:g} mm", "cum", qty=(L_o * H - ded_o) * p.t_ext_mm / 1000,
                    L=round(L_o, 3), B=p.t_ext_mm / 1000, D=H, note=f"less openings {ded_o:.2f} sqm; {n_note}"),
                row(f"Masonry in inside walls {p.t_int_mm:g} mm", "cum", qty=(L_i * H - ded_i) * p.t_int_mm / 1000,
                    L=round(L_i, 3), B=p.t_int_mm / 1000, D=H, note=f"less openings {ded_i:.2f} sqm; {n_note}")]
        a = areas(p)
        rows.append(row("Flooring (clear room areas)", "sqm", qty=a["carpet"], note=f"{len(p.rooms)} rooms"))
        rows.append(row("Roof / floor slab (built-up area per floor)", "sqm", qty=a["total"], note=f"{len(a['per_floor'])} floor(s)"))
        _, sched = marks(p)
        for m, what, w, h, n in sched:
            if m.startswith("O"):
                continue
            rows.append(row(f"{what} {m} {w:.2f} x {h:.2f} m", "nos", qty=n))
        return rows

    @classmethod
    def summary(cls, p: FloorPlanParams) -> str:
        a = areas(p)
        nf = len(a["per_floor"])
        return (f"{p.title.title()}: {nf} floor{'s' if nf > 1 else ''}, {len(p.rooms)} rooms, built-up {a['total']:.1f} sqm on a "
                f"{p.plot_width_m:g} x {p.plot_depth_m:g} m plot (coverage {a['coverage']:.1f} %, FAR {a['far']:.2f}).")

    @classmethod
    def heading(cls, p: FloorPlanParams) -> str:
        return f"PROPOSED {p.title.upper()} - PLOT {p.plot_width_m:g} m x {p.plot_depth_m:g} m"

    @staticmethod
    def text_h(p: FloorPlanParams) -> float:
        return min(0.3, max(0.1, max(p.plot_width_m, p.plot_depth_m) / 75))

    @classmethod
    def sheets(cls, p: FloorPlanParams) -> list[Sheet]:
        th = cls.text_h(p)
        a = areas(p)
        stmt = [f"Plot area {a['plot']:.2f} sqm.",
                "Built-up area: " + ", ".join(f"{floor_name(f).lower()} {v:.2f} sqm" for f, v in a["per_floor"].items())
                + f"; total {a['total']:.2f} sqm.",
                f"Ground coverage {a['coverage']:.1f} %; FAR {a['far']:.2f}."]
        _, sched = marks(p)
        sch = "Doors and windows: " + "; ".join(f"{m} {w:.2f} x {h:.2f} m ({n} nos)" for m, _, w, h, n in sched) + "."
        out = [Sheet(title="SITE PLAN", heading=f"SITE PLAN - {cls.heading(p)}", text_height=th, dim_decimals=2,
                     draw=lambda d: cls.draw_site(d, p), notes=stmt + ["All dimensions in metres."])]
        for f in p.floors():
            out.append(Sheet(title=f"{floor_name(f)} PLAN", heading=f"{floor_name(f)} PLAN - PROPOSED {p.title.upper()}",
                             text_height=th, dim_decimals=2, draw=lambda d, f=f: cls.draw_floor(d, p, f),
                             notes=["All dimensions in metres. Room sizes are clear (inside) sizes; grid dimensions are to wall centre lines.",
                                    sch, f"Floor to floor height {p.floor_height_m:g} m; door height {p.door_h_m:g} m."]))
        return out

    @classmethod
    def draw(cls, d, p: FloorPlanParams, x0: float = 0.0, y0: float = 0.0) -> None:
        cls.draw_floor(d, p, p.floors()[0])

    # ---- drawing ----------------------------------------------------------------------------------------------

    @classmethod
    def draw_floor(cls, d, p: FloorPlanParams, f: int) -> None:
        rooms = p.as_rooms()
        ops = [PL.Opening(o.floor, o.kind, o.p1, o.p2, o.wall_mm, o.into, o.room, o.to, o.height_m) for o in p.openings]
        region = PL.walls(rooms, f, ops, _rules(p))
        for poly in getattr(region, "geoms", [region]):
            if poly.area > 1e-6:
                d.filled(list(poly.exterior.coords)[:-1], [list(h.coords)[:-1] for h in poly.interiors])
        th = d.th
        mk, _ = marks(p)
        for o, m in zip(p.openings, mk):
            if o.floor != f:
                continue
            (x1, y1), (x2, y2) = o.p1, o.p2
            L = o.width
            ux, uy = (x2 - x1) / L, (y2 - y1) / L
            nx, ny = o.into
            t = o.wall_mm / 1000
            if o.kind in ("door", "main_door"):
                hx, hy = x1 + nx * t / 2, y1 + ny * t / 2
                d.line((hx, hy), (hx + nx * L, hy + ny * L), layer="A-DOOR")
                a1, a2 = math.degrees(math.atan2(uy, ux)), math.degrees(math.atan2(ny, nx))
                if (a2 - a1) % 360 > 180:
                    a1, a2 = a2, a1
                d.arc((hx, hy), L, a1, a2, layer="A-DOOR")
                cx, cy = (x1 + x2) / 2 - nx * (t / 2 + th * 0.7), (y1 + y2) / 2 - ny * (t / 2 + th * 0.7)
                d.text(cx, cy, m, h=th * 0.7)
            elif o.kind in ("window", "ventilator"):
                for k in (-0.5, 0, 0.5):
                    d.line((x1 + nx * t * k, y1 + ny * t * k), (x2 + nx * t * k, y2 + ny * t * k), layer="A-GLAZ")
                for (px, py) in (o.p1, o.p2):
                    d.line((px + nx * t / 2, py + ny * t / 2), (px - nx * t / 2, py - ny * t / 2), layer="S-OUTLINE")
                cx, cy = (x1 + x2) / 2 - nx * (t / 2 + th * 0.8), (y1 + y2) / 2 - ny * (t / 2 + th * 0.8)
                d.text(cx, cy, m, h=th * 0.7)
        for r in p.rooms:
            if r.floor != f:
                continue
            cx, cy = r.x + r.w / 2, r.y + r.d / 2
            name = r.name.upper()
            h = min(th, (r.w - 0.2) * 0.9 / max(1, 0.72 * len(name)), r.d * 0.18)
            d.text(cx, cy + h * 0.7, name, h=h)
            size = f"{r.clear_w:.2f} x {r.clear_d:.2f}"
            d.text(cx, cy - h * 0.8, size, h=min(h * 0.8, (r.w - 0.2) * 0.9 / (0.72 * len(size))))
        # grid (centre-line) chains and overall outer dimensions
        fl = [r for r in p.rooms if r.floor == f]
        xs = sorted({round(v, 3) for r in fl for v in (r.x, r.x + r.w)})
        ys = sorted({round(v, 3) for r in fl for v in (r.y, r.y + r.d)})
        te = p.t_ext_mm / 2000
        X1, X2, Y1, Y2 = xs[0] - te, xs[-1] + te, ys[0] - te, ys[-1] + te
        for a, b in zip(xs, xs[1:]):
            d.dim_h(a, b, Y1, Y1 - th * 3)
        d.dim_h(X1, X2, Y1, Y1 - th * 5.5)
        for a, b in zip(ys, ys[1:]):
            d.dim_v(a, b, X1, X1 - th * 3)
        d.dim_v(Y1, Y2, X1, X1 - th * 5.5)
        d.text((X1 + X2) / 2, Y1 - th * 8, "FRONT (ROAD SIDE)", h=th * 0.8)

    @classmethod
    def draw_site(cls, d, p: FloorPlanParams) -> None:
        W, D = p.plot_width_m, p.plot_depth_m
        th = d.th
        d.rect(0, 0, W, D)
        env = p.envelope()
        ex1, ey1, ex2, ey2 = env.bounds
        d.rect(ex1, ey1, ex2, ey2, layer="A-LEADER", dashed=True)
        rooms = p.as_rooms()
        g0 = p.floors()[0]
        outer = PL.footprint(rooms, g0).buffer(p.t_ext_mm / 2000, join_style=2)
        for poly in getattr(outer, "geoms", [outer]):
            d.filled(list(poly.exterior.coords)[:-1], [list(h.coords)[:-1] for h in poly.interiors], color=9)
        bx1, by1, bx2, by2 = outer.bounds
        nf = len(p.floors())
        d.text((bx1 + bx2) / 2, (by1 + by2) / 2, f"PROPOSED {p.title.upper()}", h=th)
        d.text((bx1 + bx2) / 2, (by1 + by2) / 2 - th * 1.6, f"{'G' if nf == 1 else f'G+{nf - 1}'}", h=th * 0.9)
        # setbacks (to the building's outer face) and the plot
        cx, cy = (bx1 + bx2) / 2, (by1 + by2) / 2
        if by1 > 1e-3:
            d.dim_v(0, by1, cx + th * 4, cx + th * 4)
        if D - by2 > 1e-3:
            d.dim_v(by2, D, cx + th * 4, cx + th * 4)
        if bx1 > 1e-3:
            d.dim_h(0, bx1, cy + th * 3, cy + th * 3)
        if W - bx2 > 1e-3:
            d.dim_h(bx2, W, cy + th * 3, cy + th * 3)
        d.dim_h(0, W, D, D + th * 3)
        d.dim_v(0, D, 0, -th * 3)
        d.text(ex1 + th * 0.4, ey2 - th * 0.8, "SETBACK LINE", h=th * 0.6, align="MIDDLE_LEFT", layer="A-LEADER")
        # road in front
        if p.road_width_m:
            rw = p.road_width_m
            shown = min(rw, max(3.0, D * 0.2))          # a wide road is shown cut short; its width is in the label
            d.line((-th * 6, 0), (W + th * 6, 0), layer="S-GROUND")
            if shown < rw:
                d.poly([(-th * 6, -shown), (W * 0.45, -shown), (W * 0.48, -shown + th * 0.6), (W * 0.52, -shown - th * 0.6),
                        (W * 0.55, -shown), (W + th * 6, -shown)], layer="S-GROUND", closed=False)
            else:
                d.line((-th * 6, -rw), (W + th * 6, -rw), layer="S-GROUND")
            d.text(W / 2, -shown / 2, f"{rw:g} m WIDE ROAD", h=th)
        else:
            d.text(W / 2, -th * 2.5, "ROAD", h=th)
        if p.front_faces:
            north = {"north": (0, -1), "south": (0, 1), "east": (1, 0), "west": (-1, 0)}[p.front_faces]
            ax, ay = W + th * 8, D - th * 4
            L = th * 3
            tip = (ax + north[0] * L, ay + north[1] * L)
            tail = (ax - north[0] * L, ay - north[1] * L)
            d.line(tail, tip, layer="A-TEXT")
            px, py = -north[1], north[0]
            d.poly([tip, (tip[0] - north[0] * th + px * th * 0.5, tip[1] - north[1] * th + py * th * 0.5),
                    (tip[0] - north[0] * th - px * th * 0.5, tip[1] - north[1] * th - py * th * 0.5)], layer="A-TEXT")
            d.text(tip[0] + north[0] * th, tip[1] + north[1] * th, "N", h=th * 1.2)
