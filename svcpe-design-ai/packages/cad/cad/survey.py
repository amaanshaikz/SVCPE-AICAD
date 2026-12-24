"""Reading levels and other tables from survey files or text pasted from a spreadsheet.

Handles comma, tab, semicolon or space separated text, an optional header row (columns are matched by name),
chainages written as 0+020 / 0/020 / 20, and files with an offset column (one line of levels is picked).
"""
from __future__ import annotations

import csv
import io
import re
from typing import Any

ALIASES: dict[str, tuple[str, ...]] = {
    "chainage_m": ("chainage", "chain", "ch", "station", "sta", "stn", "distance", "dist", "rd"),
    "ground_level_m": ("ground level", "groundlevel", "ground", "gl", "egl", "ngl", "nsl", "rl", "r.l", "reduced level",
                       "level", "elevation", "elev", "z", "height"),
    "offset_m": ("offset", "off", "os", "o/s"),
    "area_ha": ("area", "ha", "catchment"),
    "length_m": ("length", "len"),
    "remark": ("remark", "remarks", "description", "desc", "note", "notes", "feature", "code"),
    "label": ("label", "name", "description", "desc", "remark", "remarks", "note"),
}


class ParseError(ValueError):
    pass


def parse_chainage(s: Any) -> float:
    """20 -> 20.0; '0+020' -> 20.0; '1+250.5' -> 1250.5; '0/020' -> 20.0; '20 m' -> 20.0."""
    if isinstance(s, bool):
        raise ParseError("not a chainage")
    if isinstance(s, (int, float)):
        return float(s)
    t = str(s).strip().lower().replace(" ", "").rstrip("m")
    m = re.fullmatch(r"(-?\d+)[+/](\d+(?:\.\d+)?)", t)
    if m:
        return float(m.group(1)) * 1000 + float(m.group(2))
    try:
        return float(t)
    except ValueError as e:
        raise ParseError(f"'{s}' is not a chainage") from e


def _number(s: Any) -> float:
    if isinstance(s, bool):
        raise ParseError("not a number")
    if isinstance(s, (int, float)):
        return float(s)
    t = str(s).strip().replace(",", "")
    t = re.sub(r"\s*(m|mm|ha)$", "", t, flags=re.I)
    try:
        return float(t)
    except ValueError as e:
        raise ParseError(f"'{s}' is not a number") from e


def _rows(text: str) -> list[list[str]]:
    lines = [ln for ln in text.replace("\r\n", "\n").replace("\r", "\n").split("\n") if ln.strip()]
    if not lines:
        return []
    head = lines[:20]
    for delim in ("\t", ",", ";", "|"):          # the separator most lines use (title lines above a table have none)
        if sum(delim in ln for ln in head) >= max(2, 0.6 * len(head)) or all(delim in ln for ln in head):
            return [[c.strip() for c in r] for r in csv.reader(io.StringIO("\n".join(lines)), delimiter=delim)]
    return [ln.split() for ln in lines]


def _is_numberish(c: str) -> bool:
    try:
        parse_chainage(c)
        return True
    except ParseError:
        return False


def _match(header: list[str], col: str) -> int | None:
    names = [re.sub(r"[\s_()\[\]]+", " ", h.lower().replace(".", "")).strip() for h in header]   # R.L. -> rl
    for alias in ALIASES.get(col, (col,)):
        alias = alias.replace(".", "")
        for i, n in enumerate(names):
            if n == alias or n.startswith(alias + " ") or n.replace(" ", "") == alias.replace(" ", ""):
                return i
    return None


def parse_table(text: str, columns: list[dict], offset_m: float | None = None) -> tuple[list[dict], str]:
    """Rows of `columns` ([{id, kind: number|chainage|text, required}]) from text. Returns (rows, note).
    With a header, columns are found by name; without one, by position in the order given."""
    rows = _rows(text)
    if not rows:
        raise ParseError("no rows found")
    first = next((k for k, r in enumerate(rows) if any(_is_numberish(c) for c in r[:2])), None)
    if first is None:
        raise ParseError("no rows with numbers found")
    header = rows[first - 1] if first > 0 else None          # lines above it are a title and the header
    body = [r for r in rows[first:] if any(_is_numberish(c) for c in r[:2])]   # skip totals / notes lines
    note = ""
    if header:
        idx = {c["id"]: _match(header, c["id"]) for c in columns}
        missing = [c["id"] for c in columns if c.get("required", True) and idx[c["id"]] is None]
        if missing:
            raise ParseError(f"could not find column(s) {', '.join(missing)} in the header: {', '.join(header)}")
        off = _match(header, "offset_m")
        if off is not None and "offset_m" not in idx:
            offsets = sorted({round(_number(r[off]), 3) for r in body if len(r) > off and _is_numberish(r[off])})
            if len(offsets) > 1:
                if offset_m is None:
                    raise ParseError("the file has levels at several offsets ("
                                     + ", ".join(f"{o:g}" for o in offsets[:12]) + " m): say which offset is the drain line")
                body = [r for r in body if len(r) > off and _is_numberish(r[off]) and abs(_number(r[off]) - offset_m) < 1e-3]
                if not body:
                    raise ParseError(f"no levels at offset {offset_m:g} m")
                note = f"levels at offset {offset_m:g} m"
    else:
        idx = {c["id"]: n for n, c in enumerate(columns)}
    out = []
    for ln, r in enumerate(body, 2 if header else 1):
        rec: dict[str, Any] = {}
        for c in columns:
            i = idx[c["id"]]
            cell = r[i] if i is not None and i < len(r) else ""
            if cell == "":
                if c.get("required", True):
                    raise ParseError(f"line {ln}: {c['id']} is empty")
                rec[c["id"]] = "" if c.get("kind", "number") == "text" else None
                continue
            try:
                kind = c.get("kind", "number")
                rec[c["id"]] = parse_chainage(cell) if kind == "chainage" else _number(cell) if kind == "number" else cell[:120]
            except ParseError as e:
                raise ParseError(f"line {ln}: {e}") from e
        out.append(rec)
    return out, note


def parse_numbers(v: Any) -> list[float]:
    """'20, 45.5, 0+120' or [20, 45.5] -> [20.0, 45.5, 120.0] (chainage notation allowed)."""
    if isinstance(v, str):
        v = [x for x in re.split(r"[,;\s]+", v.strip()) if x]
    if not isinstance(v, list):
        raise ParseError("expected a list of numbers")
    return [parse_chainage(x) for x in v]


TEXT_EXT = {".csv", ".txt", ".tsv", ".xyz", ".asc"}
EXCEL_EXT = {".xlsx", ".xlsm"}


def file_text(filename: str, data: bytes) -> str:
    """A survey or schedule file as plain text rows (tab-separated for spreadsheets), ready for parse_table.
    Spreadsheets: the sheet with the most rows of numbers. Raises ParseError for formats it cannot read."""
    ext = ("." + filename.rsplit(".", 1)[-1].lower()) if "." in filename else ""
    if ext in EXCEL_EXT:
        import io
        import openpyxl
        try:
            wb = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=True)
        except Exception as e:  # noqa: BLE001 - any unreadable workbook
            raise ParseError(f"cannot read {filename} as an Excel workbook") from e
        best, best_n = "", -1
        for ws in wb.worksheets:
            lines, n = [], 0
            for row in ws.iter_rows(values_only=True):
                cells = ["" if c is None else (f"{c:g}" if isinstance(c, float) else str(c)) for c in row]
                while cells and not cells[-1]:
                    cells.pop()
                if not cells:
                    continue
                lines.append("\t".join(cells))
                n += sum(1 for c in cells if _is_numberish(c)) >= 2
            if n > best_n:
                best, best_n = "\n".join(lines), n
        wb.close()
        return best
    if ext == ".xls":
        raise ParseError("old .xls workbooks are not supported: save it as .xlsx or CSV")
    if ext in TEXT_EXT or not ext:
        for enc in ("utf-8-sig", "latin-1"):
            try:
                return data.decode(enc)
            except UnicodeDecodeError:
                continue
    raise ParseError(f"{filename}: give the levels as CSV, TXT or an Excel .xlsx file")
