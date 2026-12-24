"""Floor plan geometry: rooms as rectangles on wall centre lines, snapped to a grid; doors, windows, walls, access,
stacking and areas.

Coordinates are metres in the plot: x from the plot's left boundary, y from its front boundary (the road side).
Rooms are wall centre-line rectangles; clear (carpet) sizes deduct half of each wall.
"""
from __future__ import annotations

import math
from collections import deque
from dataclasses import dataclass, field

from shapely.geometry import LineString, Polygon, box
from shapely.ops import unary_union

KINDS = ["living", "dining", "kitchen", "bedroom", "toilet", "bath", "utility", "store", "pooja", "study", "office",
         "shop", "passage", "lobby", "stair", "parking", "sitout", "balcony", "other"]
HABITABLE = {"living", "dining", "kitchen", "bedroom", "study", "office", "shop"}
WET = {"kitchen", "toilet", "bath", "utility"}
CIRCULATION = {"living", "dining", "passage", "lobby"}
OPEN = {"parking", "sitout", "balcony"}
SMALL_DOOR = {"toilet", "bath", "store", "pooja"}
# where a room's door goes when the engineer does not say (first match that shares a long enough wall)
DOOR_PRIORITY = {
    "toilet": ["passage", "lobby", "bedroom", "dining", "living"],
    "bath": ["passage", "lobby", "bedroom", "dining", "living"],
    "kitchen": ["dining", "living", "passage", "lobby"],
    "utility": ["kitchen", "dining", "passage"],
    "stair": ["lobby", "passage", "living", "dining"],
}
DEFAULT_PRIORITY = ["passage", "lobby", "living", "dining", "bedroom"]
EPS = 1e-6


@dataclass
class Room:
    name: str
    kind: str
    floor: int
    x: float
    y: float
    w: float
    d: float
    door_to: str = ""

    @property
    def x2(self) -> float:
        return self.x + self.w

    @property
    def y2(self) -> float:
        return self.y + self.d

    @property
    def area(self) -> float:
        return self.w * self.d

    @property
    def poly(self) -> Polygon:
        return box(self.x, self.y, self.x2, self.y2)

    def edges(self) -> list[tuple[str, LineString]]:
        x, y, X, Y = self.x, self.y, self.x2, self.y2
        return [("front", LineString([(x, y), (X, y)])), ("right", LineString([(X, y), (X, Y)])),
                ("rear", LineString([(X, Y), (x, Y)])), ("left", LineString([(x, Y), (x, y)]))]


@dataclass
class Opening:
    """A door or window in a wall: the gap from p1 to p2 on the wall centre line."""
    floor: int
    kind: str                 # main_door, door, opening, window, ventilator
    p1: tuple[float, float]
    p2: tuple[float, float]
    wall_mm: float
    into: tuple[float, float] = (0.0, 0.0)   # unit normal pointing into the room the door swings into
    room: str = ""
    to: str = ""              # the other room, or "outside"
    height_m: float = 0.0

    @property
    def width(self) -> float:
        return math.dist(self.p1, self.p2)


@dataclass
class Layout:
    rooms: list[Room]
    openings: list[Opening] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)    # stops: the layout does not work
    warnings: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)


# ---- snapping ----------------------------------------------------------------------------------------------------

def _cluster(values: list[float], grid: float, tol: float) -> dict[float, float]:
    """Edges within `tol` of each other become one edge on the grid."""
    from collections import Counter
    out: dict[float, float] = {}
    count = Counter(values)
    vs = sorted(count)
    group: list[float] = []

    def flush():
        if group:     # the edge most rooms already share wins (ties: the middle one), so one stray room moves, not all
            best = max(count[g] for g in group)
            tops = [g for g in group if count[g] == best]
            rep = round(tops[len(tops) // 2] / grid) * grid
            for g in group:
                out[g] = round(rep, 4)
    for v in vs:
        if group and v - group[0] > tol + EPS:
            flush()
            group = []
        group.append(v)
    flush()
    return out


def snap(rooms: list[Room], grid: float, tol: float) -> tuple[list[Room], list[str]]:
    """Round every edge to the grid and join edges closer than `tol` (closes slivers and small overlaps)."""
    xs = _cluster([v for r in rooms for v in (r.x, r.x2)], grid, tol)
    ys = _cluster([v for r in rooms for v in (r.y, r.y2)], grid, tol)
    out, moves = [], []
    for r in rooms:
        x, X, y, Y = xs[r.x], xs[r.x2], ys[r.y], ys[r.y2]
        n = Room(r.name, r.kind, r.floor, x, y, round(X - x, 4), round(Y - y, 4), r.door_to)
        if max(abs(n.x - r.x), abs(n.x2 - r.x2), abs(n.y - r.y), abs(n.y2 - r.y2)) > 0.0005:
            moves.append(f"{r.name}: {r.w:.3f} x {r.d:.3f} at ({r.x:.3f}, {r.y:.3f}) -> {n.w:.2f} x {n.d:.2f} at ({n.x:.2f}, {n.y:.2f})")
        out.append(n)
    return out, moves


# ---- relations ---------------------------------------------------------------------------------------------------

def footprint(rooms: list[Room], floor: int):
    return unary_union([r.poly for r in rooms if r.floor == floor])


def shared(a: Room, b: Room) -> LineString | None:
    """The wall two rooms on the same floor share (None if they only touch at a corner or not at all)."""
    if a.floor != b.floor:
        return None
    g = a.poly.boundary.intersection(b.poly.boundary)
    lines = [x for x in getattr(g, "geoms", [g]) if isinstance(x, LineString) and x.length > EPS]
    return max(lines, key=lambda x: x.length) if lines else None


def exterior(r: Room, foot) -> list[LineString]:
    """Pieces of the room's walls on the outside of the floor's footprint, longest first."""
    g = r.poly.boundary.intersection(foot.boundary)
    lines = [x for x in getattr(g, "geoms", [g]) if isinstance(x, LineString) and x.length > EPS]
    from shapely.ops import linemerge
    if len(lines) > 1:
        m = linemerge(lines)
        lines = list(getattr(m, "geoms", [m]))
    return sorted(lines, key=lambda x: -x.length)


def _straight(seg: LineString) -> list[LineString]:
    """Split a merged boundary piece into straight segments."""
    c = list(seg.coords)
    out = []
    for a, b in zip(c, c[1:]):
        if math.dist(a, b) > EPS:
            out.append(LineString([a, b]))
    return out


def overlaps(rooms: list[Room]) -> list[str]:
    out = []
    for i, a in enumerate(rooms):
        for b in rooms[i + 1:]:
            if a.floor == b.floor:
                ov = a.poly.intersection(b.poly).area
                if ov > 0.001:
                    out.append(f"{a.name} and {b.name} overlap by {ov:.2f} sqm")
    return out


def _into(seg: LineString, r: Room) -> tuple[float, float]:
    (x1, y1), (x2, y2) = seg.coords[0], seg.coords[-1]
    L = math.dist((x1, y1), (x2, y2))
    ux, uy = (x2 - x1) / L, (y2 - y1) / L
    nx, ny = -uy, ux
    mx, my = (x1 + x2) / 2, (y1 + y2) / 2
    if not r.poly.buffer(-1e-4).contains(LineString([(mx, my), (mx + nx * 0.01, my + ny * 0.01)]).centroid):
        nx, ny = -nx, -ny
    return nx, ny


def _place(seg: LineString, width: float, wall_t: float, centred: bool, avoid: list[tuple[float, float]] = ()) -> tuple | None:
    """A gap of `width` on a straight wall segment: near its start (doors) or centred (windows), clear of the
    walls at its ends by half a wall plus 0.1 m, and clear of the gaps in `avoid` (positions along the segment)."""
    (x1, y1), (x2, y2) = seg.coords[0], seg.coords[-1]
    L = seg.length
    c = wall_t / 2 + 0.1
    if width > L - 2 * c + EPS:
        return None
    cands = [L / 2 - width / 2] if centred else [c, L - c - width]
    if centred:
        cands += [c, L - c - width]
    for s in cands:
        if all(s + width <= a - 0.15 + EPS or s >= b + 0.15 - EPS for a, b in avoid):
            ux, uy = (x2 - x1) / L, (y2 - y1) / L
            return (round(x1 + ux * s, 4), round(y1 + uy * s, 4)), (round(x1 + ux * (s + width), 4), round(y1 + uy * (s + width), 4)), s
    return None


@dataclass
class Rules:
    t_ext_mm: float
    t_int_mm: float
    door_main_m: float
    door_room_m: float
    door_small_m: float
    door_h_m: float
    window_h_m: float
    window_ratio: float            # glazing area / floor area for habitable rooms
    vent_w_m: float = 0.6
    vent_h_m: float = 0.45


def openings(rooms: list[Room], rules: Rules) -> Layout:
    lay = Layout(rooms=rooms)
    floors = sorted({r.floor for r in rooms})
    feet = {f: footprint(rooms, f) for f in floors}
    by_name = {r.name: r for r in rooms}
    used: dict[int, list[tuple]] = {}    # floor -> (p1, p2) of the gaps placed so far

    def wall_t(seg: LineString, f: int) -> float:
        on_edge = seg.intersection(feet[f].boundary).length >= seg.length - 1e-4
        return rules.t_ext_mm if on_edge else rules.t_int_mm

    def gaps(seg: LineString, f: int) -> list[tuple[float, float]]:
        """Gaps already on this wall line (from either room's side), as distances along the segment."""
        p0 = seg.coords[0]
        out = []
        for a, b in used.get(f, []):
            if seg.distance(LineString([a, b]).centroid) < 1e-3:
                out.append(tuple(sorted((math.dist(p0, a), math.dist(p0, b)))))
        return out

    def add(r: Room, seg_any: LineString, width: float, kind: str, to: str, centred=False, height=0.0) -> bool:
        for seg in sorted(_straight(seg_any), key=lambda s: -s.length):
            t = wall_t(seg, r.floor)
            hit = _place(seg, width, t / 1000, centred, gaps(seg, r.floor))
            if hit:
                p1, p2, _ = hit
                lay.openings.append(Opening(r.floor, kind, p1, p2, t, _into(seg, r), r.name, to, height))
                used.setdefault(r.floor, []).append((p1, p2))
                return True
        return False

    def door_w(r: Room) -> float:
        return rules.door_small_m if r.kind in SMALL_DOOR else rules.door_room_m

    connected: set[frozenset] = set()
    # explicit doors first
    for r in rooms:
        if not r.door_to:
            continue
        for target in [t.strip() for t in r.door_to.split(",") if t.strip()]:
            if target.lower() == "outside":
                ext = exterior(r, feet[r.floor])
                main = r.floor == min(floors)
                if not ext:
                    lay.problems.append(f"{r.name} has a door to outside but no outside wall")
                elif not add(r, _front_first(ext), rules.door_main_m if main else door_w(r), "main_door" if main else "door", "outside"):
                    lay.problems.append(f"{r.name}: no outside wall long enough for a {rules.door_main_m:g} m door")
                continue
            o = by_name.get(target)
            seg = shared(r, o) if o else None
            if o is None:
                lay.problems.append(f"{r.name} opens into '{target}', which is not in the layout")
            elif seg is None:
                lay.problems.append(f"{r.name} opens into {target}, but they share no wall")
            elif not add(r, seg, door_w(r) if r.kind != "stair" else rules.door_room_m, "door", target):
                lay.problems.append(f"{r.name}: the wall shared with {target} is too short for a door")
            else:
                connected.add(frozenset((r.name, target)))
    # main entrance when none was given: the ground-floor living room (or lobby/passage/parking) facing the road
    g0 = min(floors) if floors else 0
    if not any(o.to == "outside" for o in lay.openings):
        for kind in ("living", "lobby", "passage", "sitout", "parking"):
            cand = [r for r in rooms if r.floor == g0 and r.kind == kind and exterior(r, feet[g0])]
            if cand:
                r = min(cand, key=lambda r: r.y)
                if add(r, _front_first(exterior(r, feet[g0])), rules.door_main_m, "main_door", "outside"):
                    lay.notes.append(f"Main door placed in {r.name}")
                    break
    # parking and sit-outs on the ground floor open to the outside across their road-side wall
    for r in rooms:
        if r.kind in OPEN and r.floor == g0 and exterior(r, feet[g0]):
            seg = _front_first(exterior(r, feet[g0]))
            w = min(3.0, seg.length - rules.t_ext_mm / 1000 - 0.2)
            if w >= rules.door_room_m:
                add(r, seg, round(w, 2), "opening", "outside", centred=True)
    # circulation spaces open into each other
    for i, a in enumerate(rooms):
        for b in rooms[i + 1:]:
            if a.kind in CIRCULATION and b.kind in CIRCULATION and frozenset((a.name, b.name)) not in connected:
                seg = shared(a, b)
                if seg is not None and seg.length >= 1.2:
                    w = min(seg.length - (rules.t_int_mm / 1000 + 0.2), max(rules.door_room_m, seg.length * 0.5))
                    if add(a, seg, round(w, 2), "opening", b.name, centred=True):
                        connected.add(frozenset((a.name, b.name)))
    # every other room gets one door, to the best neighbour
    for r in rooms:
        # a room needs its own door; a toilet opening into a bedroom does not give the bedroom a way in
        if r.kind in CIRCULATION or r.door_to or any(o.room == r.name and o.kind != "window" for o in lay.openings):
            continue
        prio = DOOR_PRIORITY.get(r.kind, DEFAULT_PRIORITY)
        nbrs = [(o, shared(r, o)) for o in rooms if o is not r]
        nbrs = [(o, s) for o, s in nbrs if s is not None and s.length >= door_w(r) + rules.t_int_mm / 1000 + 0.2]
        nbrs.sort(key=lambda os: (prio.index(os[0].kind) if os[0].kind in prio else 99, -os[1].length))
        placed = False
        for o, s in nbrs:
            if o.kind not in prio and o.kind not in OPEN:
                continue
            if add(r, s, door_w(r), "door", o.name):
                connected.add(frozenset((r.name, o.name)))
                placed = True
                break
        if not placed and r.kind in OPEN | {"stair"} and r.floor == g0 and exterior(r, feet[g0]):
            placed = add(r, _front_first(exterior(r, feet[g0])), rules.door_main_m, "opening", "outside")
        if not placed:
            lay.problems.append(f"{r.name} has no door: it shares no wall long enough with a passage, lobby, living, "
                                f"dining room or bedroom (say which room it opens into)")
    # windows and ventilators on outside walls
    for r in rooms:
        ext = exterior(r, feet[r.floor])
        if r.kind in HABITABLE:
            need = rules.window_ratio * clear_area(r, rooms, feet, rules)
            got = 0.0
            for seg_any in ext:
                for seg in sorted(_straight(seg_any), key=lambda s: -s.length):
                    if got >= need - 1e-6:
                        break
                    w = min(math.ceil((need - got) / rules.window_h_m * 10) / 10,
                            seg.length - rules.t_ext_mm / 1000 - 0.4)
                    w = max(w, 0.6)
                    if add(r, seg, round(w, 2), "window", "outside", centred=True, height=rules.window_h_m):
                        got += w * rules.window_h_m
            if not ext:
                lay.warnings.append(f"{r.name} has no outside wall: no natural light or air")
            elif got < need - 1e-6:
                lay.warnings.append(f"{r.name}: windows {got:.2f} sqm, under {rules.window_ratio:g} x floor area = {need:.2f} sqm")
        elif r.kind in {"toilet", "bath", "utility"}:
            if not ext or not add(r, ext[0], rules.vent_w_m, "ventilator", "outside", centred=True, height=rules.vent_h_m):
                lay.warnings.append(f"{r.name} has no outside wall for a ventilator: provide a ventilation shaft or exhaust")
    return lay


def _front_first(ext: list[LineString]) -> LineString:
    """The outside wall piece nearest the road (lowest y), for entrances."""
    segs = [s for e in ext for s in _straight(e)]
    return min(segs, key=lambda s: (round(min(s.coords[0][1], s.coords[-1][1]), 2), -s.length))


# ---- areas -------------------------------------------------------------------------------------------------------

def clear_area(r: Room, rooms: list[Room], feet: dict, rules: Rules) -> float:
    w, d = clear_size(r, feet[r.floor], rules)
    return w * d


def clear_size(r: Room, foot, rules: Rules) -> tuple[float, float]:
    t = {}
    for side, e in r.edges():
        ext = e.intersection(foot.boundary).length >= e.length - 1e-4
        t[side] = (rules.t_ext_mm if ext else rules.t_int_mm) / 2000
    return max(0.0, r.w - t["left"] - t["right"]), max(0.0, r.d - t["front"] - t["rear"])


def built_up(foot, t_ext_mm: float) -> float:
    return foot.buffer(t_ext_mm / 2000, join_style=2).area


def wall_lengths(rooms: list[Room], floor: int) -> tuple[float, float]:
    """(outside, inside) wall centre-line lengths on a floor."""
    foot = footprint(rooms, floor)
    inner = unary_union([r.poly.boundary for r in rooms if r.floor == floor]).difference(foot.boundary.buffer(1e-4))
    return foot.boundary.length, inner.length


def walls(rooms: list[Room], floor: int, ops: list[Opening], rules: Rules):
    """Wall region in plan (polygon or multipolygon), less the openings."""
    foot = footprint(rooms, floor)
    pieces = []
    for r in rooms:
        if r.floor != floor:
            continue
        for _, e in r.edges():
            ext = e.intersection(foot.boundary)
            for part, t in ((ext, rules.t_ext_mm), (e.difference(foot.boundary.buffer(1e-4)), rules.t_int_mm)):
                for seg in getattr(part, "geoms", [part]):
                    if isinstance(seg, LineString) and seg.length > EPS:
                        pieces.append(seg.buffer(t / 2000, cap_style=3, join_style=2))
    region = unary_union(pieces)
    cuts = [_gap(o) for o in ops if o.floor == floor]
    return region.difference(unary_union(cuts)) if cuts else region


def _gap(o: Opening) -> Polygon:
    (x1, y1), (x2, y2) = o.p1, o.p2
    L = math.dist(o.p1, o.p2)
    ux, uy = (x2 - x1) / L, (y2 - y1) / L
    nx, ny = -uy, ux
    h = o.wall_mm / 2000 + 0.01
    return Polygon([(x1 + nx * h, y1 + ny * h), (x2 + nx * h, y2 + ny * h), (x2 - nx * h, y2 - ny * h), (x1 - nx * h, y1 - ny * h)])


# ---- checks ------------------------------------------------------------------------------------------------------

def access(rooms: list[Room], ops: list[Opening]) -> list[str]:
    """Rooms that cannot be reached from outside through doors and stairs."""
    adj: dict[str, set[str]] = {r.name: set() for r in rooms}
    adj["outside"] = set()
    for o in ops:
        if o.kind in ("window", "ventilator"):
            continue
        adj.setdefault(o.room, set()).add(o.to)
        adj.setdefault(o.to, set()).add(o.room)
    stairs = [r for r in rooms if r.kind == "stair"]
    for a in stairs:
        for b in stairs:
            if b.floor == a.floor + 1 and a.poly.intersection(b.poly).area >= 0.5 * min(a.area, b.area):
                adj[a.name].add(b.name)
                adj[b.name].add(a.name)
    seen, q = {"outside"}, deque(["outside"])
    while q:
        n = q.popleft()
        for m in adj.get(n, ()):
            if m not in seen:
                seen.add(m)
                q.append(m)
    return [r.name for r in rooms if r.name not in seen]


def stairs_aligned(rooms: list[Room]) -> list[str]:
    out = []
    floors = sorted({r.floor for r in rooms})
    for f in floors[1:]:
        below = [r for r in rooms if r.kind == "stair" and r.floor == f - 1]
        here = [r for r in rooms if r.kind == "stair" and r.floor == f]
        if not below or not here:
            out.append(f"No stair from floor {f - 1} to floor {f}" if not below else f"The stair from floor {f - 1} does not arrive on floor {f}")
            continue
        if not any(a.poly.intersection(b.poly).area >= 0.5 * min(a.area, b.area) for a in below for b in here):
            out.append(f"The stairs on floors {f - 1} and {f} are not above each other")
    return out


def wet_stacked(rooms: list[Room]) -> list[str]:
    out = []
    for r in rooms:
        if r.kind in WET and r.floor > min(x.floor for x in rooms):
            below = [b for b in rooms if b.floor == r.floor - 1 and b.kind in WET]
            if not any(r.poly.intersection(b.poly).area >= 0.25 * r.area for b in below):
                out.append(f"{r.name} (floor {r.floor}) is not above a wet area: its drain and water lines cross dry rooms below")
    return out


def outside_envelope(rooms: list[Room], env: Polygon, t_ext_mm: float) -> list[str]:
    out = []
    for f in sorted({r.floor for r in rooms}):
        outer = footprint(rooms, f).buffer(t_ext_mm / 2000, join_style=2)
        over = outer.difference(env)
        if over.area > 0.001:
            names = [r.name for r in rooms if r.floor == f and r.poly.buffer(t_ext_mm / 2000, join_style=2).difference(env).area > 0.001]
            out.append(f"Floor {f}: {', '.join(names)} extend {over.area:.2f} sqm beyond the setback lines (outer wall face)")
    return out
