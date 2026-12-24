"""Calculation steps and the calculation sheet (A4 PDF) issued with an approved design."""
from __future__ import annotations

from typing import Any

from pydantic import BaseModel

FIRM = "Sri Venkateswara Consultancy for Planning & Engineering, Hyderabad"


class Step(BaseModel):
    title: str
    formula: str = ""
    working: str = ""
    result: str = ""
    ref: str = ""
    table: list[list[str]] | None = None     # optional table, first row = headings


_ASCII = str.maketrans({"≥": ">=", "≤": "<=", "³": "3", "²": "2", "×": "x", "·": ".", "–": "-", "—": "-", "√": "sqrt",
                        "‘": "'", "’": "'", "“": '"', "”": '"', "…": "...", "→": "->", "°": " deg", "±": "+/-"})


def _t(s: Any) -> str:
    return str(s).translate(_ASCII).encode("latin-1", "replace").decode("latin-1")


SOURCE_TEXT = {"engineer": "engineer", "file": "from file", "photo": "read from photo, confirmed",
               "suggested": "suggested, confirmed", "default": "default convention"}


def render_pdf(*, title: str, type_title: str, version: int, status: str, engine_version: str, date: str,
               inputs: list[dict], steps: list[dict], results: list[tuple[str, str]], flags: list[dict],
               reasons: dict[str, str], quantities: list[dict], approved_by: str = "") -> bytes:
    """inputs: [{label, value, source, basis}] in spec order. steps: Step dicts. flags: Flag dicts."""
    from fpdf import FPDF
    from fpdf.enums import XPos, YPos

    class Sheet(FPDF):
        def header(self):
            self.set_font("Helvetica", "B", 9)
            self.cell(0, 5, _t(FIRM), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
            self.set_font("Helvetica", "", 8)
            self.cell(0, 4, _t(f"DESIGN CALCULATION SHEET - {title} - v{version} - {status}"), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
            self.line(self.l_margin, self.get_y() + 1, self.w - self.r_margin, self.get_y() + 1)
            self.ln(4)

        def footer(self):
            self.set_y(-12)
            self.set_font("Helvetica", "I", 7)
            self.cell(0, 4, _t(f"SVCPE Design AI engine {engine_version} - {date} - for review and signature by the responsible "
                               f"engineer - page {self.page_no()}/{{nb}}"), align="C")

    pdf = Sheet(format="A4")
    pdf.alias_nb_pages()
    pdf.set_auto_page_break(True, margin=16)
    pdf.add_page()
    W = pdf.w - pdf.l_margin - pdf.r_margin

    def h(text: str):
        pdf.ln(2)
        pdf.set_font("Helvetica", "B", 11)
        pdf.cell(0, 7, _t(text), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        pdf.set_font("Helvetica", "", 9)

    def para(text: str, style: str = "", size: float = 9):
        pdf.set_font("Helvetica", style, size)
        pdf.multi_cell(W, 4.6, _t(text), new_x=XPos.LMARGIN, new_y=YPos.NEXT)

    pdf.set_font("Helvetica", "B", 14)
    pdf.multi_cell(W, 7, _t(title), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    para(f"{type_title} - version {version} - {status}" + (f" - approved by {approved_by}" if approved_by else ""), size=9.5)

    h("1. Design inputs")
    with pdf.table(col_widths=(46, 30, 24), text_align=("LEFT", "LEFT", "LEFT"), line_height=4.6) as table:
        r = table.row()
        for c in ("Input", "Value", "Source"):
            r.cell(c)
        for i in inputs:
            r = table.row()
            r.cell(_t(i["label"]))
            r.cell(_t(i["value"]))
            src = SOURCE_TEXT.get(i["source"], i["source"])
            r.cell(_t(src + (f" ({i['basis']})" if i.get("basis") else "")))

    h("2. Calculations")
    if not steps:
        para("No calculations for this design: all sizes are engineer inputs.")
    for n, s in enumerate(steps, 1):
        para(f"2.{n} {s['title']}", "B")
        if s.get("formula"):
            para(s["formula"])
        if s.get("working"):
            para(s["working"])
        if s.get("table"):
            pdf.set_font("Helvetica", "", 7.5)
            with pdf.table(line_height=3.8, text_align="CENTER") as table:
                for row in s["table"]:
                    r = table.row()
                    for cell in row:
                        r.cell(_t(cell))
            pdf.set_font("Helvetica", "", 9)
            pdf.ln(1)
        if s.get("result"):
            para("Result: " + s["result"], "B")
        if s.get("ref"):
            para("Reference: " + s["ref"], "I", 8)
        pdf.ln(1)

    if results:
        h("3. Results")
        with pdf.table(col_widths=(60, 40), line_height=4.6, first_row_as_headings=False) as table:
            for k, v in results:
                r = table.row()
                r.cell(_t(k))
                r.cell(_t(v))

    h("4. Checks")
    if not flags:
        para("All universal checks passed. No profile warnings.")
    for f in flags:
        tag = {"stop": "STOP", "warning": "WARNING", "note": "NOTE"}[f["level"]]
        layer = f"profile {f['profile']}" if f.get("profile") else "universal"
        para(f"[{tag}] {f['message']}", "B" if f["level"] != "note" else "")
        para(f"{layer}; {f.get('source', '')}", "I", 8)
        if f["id"] in reasons:
            para(f"Engineer's reason: {reasons[f['id']]}")
        pdf.ln(0.5)

    h("5. Quantities")
    with pdf.table(col_widths=(70, 20, 10), text_align=("LEFT", "RIGHT", "LEFT"), line_height=4.6) as table:
        r = table.row()
        for c in ("Item", "Quantity", "Unit"):
            r.cell(c)
        for q in quantities:
            r = table.row()
            r.cell(_t(q["item"] + (f" ({q['note']})" if q.get("note") else "")))
            r.cell(f"{q['qty']:.3f}")
            r.cell(_t(q["unit"]))
    return bytes(pdf.output())
