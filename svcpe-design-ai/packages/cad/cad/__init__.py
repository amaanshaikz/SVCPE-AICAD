"""SVCPE CAD engine.

Engineered design types (inputs -> calculations -> section -> drawing, quantities, guardrails):
    from cad.types import run_design, status, TYPES
    result = run_design("drain", stored_values, profiles=[])

Section templates (geometry and quantities from section parameters):
    ev = evaluate("road_section", params)      # validated params, geometry checks, quantities, summary
    files = render("road_section", params, Meta(project="..."))   # {"dxf": bytes, "svg": bytes, "pdf": bytes}
    drawing_set = render_set("drain_reaches", params, meta)       # {"sheets": [{title, dxf, svg}], "pdf": all sheets}
"""
from __future__ import annotations

import copy
import io

from pydantic import BaseModel, ValidationError

from .core import Check, QtyRow, Sheet, Template
from .draw import Drafter, Meta
from .templates.drain_reaches import DrainReaches
from .templates.rect_drain import RectDrain
from .templates.drafted import Drafted
from .templates.floor_plan import FloorPlan
from .templates.road_drain_profile import RoadDrainProfile
from .templates.road_profile import RoadProfile
from .templates.road_section import RoadSection
from .templates.road_with_drain import RoadWithDrain

TEMPLATES: dict[str, type[Template]] = {t.id: t for t in (RoadSection, RectDrain, RoadWithDrain, DrainReaches, RoadProfile,
                                                         RoadDrainProfile, FloorPlan, Drafted)}

__all__ = ["TEMPLATES", "Evaluation", "evaluate", "render", "render_set", "sheet_titles", "Meta", "Check", "QtyRow",
           "template_catalog"]


class Evaluation(BaseModel):
    template_id: str
    params: dict
    summary: str
    heading: str
    checks: list[Check]
    quantities: list[QtyRow]

    @property
    def ok(self) -> bool:
        return not any(c.level == "error" for c in self.checks)


def get(template_id: str) -> type[Template]:
    if template_id not in TEMPLATES:
        raise KeyError(f"Unknown template '{template_id}'. Available: {', '.join(TEMPLATES)}")
    return TEMPLATES[template_id]


def evaluate(template_id: str, params: dict) -> Evaluation:
    """Validate params (raises pydantic.ValidationError on bad input), run geometry checks, compute quantities.
    Design guardrails (universal checks and profiles) run in cad.types.run_design."""
    T = get(template_id)
    p = T.parse(params)
    checks = T.checks(p)
    return Evaluation(template_id=template_id, params=p.model_dump(mode="json"), summary=T.summary(p),
                      heading=T.heading(p), checks=checks, quantities=T.quantities(p))


def _text_height(template_id: str, p) -> tuple[float, int]:
    if template_id == "rect_drain":
        return min(0.10, max(0.022, (p.overall_width_mm / 1000) / 22)), 2
    if template_id == "road_with_drain":
        sh = p.road.shoulder.width_m if p.road.shoulder else 0
        span = p.road.width_m + 2 * sh + 2 * (p.gap_m + p.drain.overall_width_mm / 1000)
        return min(0.2, max(0.04, span / 55)), 3
    sh = p.shoulder.width_m if p.shoulder else 0
    return min(0.2, max(0.04, (p.width_m + 2 * sh) / 45)), 3


def _sheets(template_id: str, p) -> list[Sheet]:
    T = get(template_id)
    sheets = T.sheets(p)
    if sheets:
        return sheets
    th, dec = _text_height(template_id, p)
    notes = []
    if template_id == "road_section" and RoadSection.vertical_scale(p) > 1.01:
        notes.append("Layer thicknesses are exaggerated for clarity (NOT TO SCALE). Dimensions govern.")
    return [Sheet(title="TYPICAL CROSS SECTION", heading=T.heading(p), draw=lambda d: T.draw(d, p), text_height=th,
                  dim_decimals=dec, notes=notes)]


def sheet_titles(template_id: str, params: dict) -> list[str]:
    return [s.title for s in _sheets(template_id, get(template_id).parse(params))]


def build_docs(template_id: str, params: dict, meta: Meta | None = None) -> list[tuple[str, object]]:
    """One ezdxf document per drawing sheet: [(sheet title, doc)]."""
    p = get(template_id).parse(params)
    meta = meta or Meta()
    sheets = _sheets(template_id, p)
    out = []
    for k, sh in enumerate(sheets, 1):
        d = Drafter(text_height=sh.text_height, dim_decimals=sh.dim_decimals)
        sh.draw(d)
        m = copy.copy(meta)
        m.drawing_title = sh.title
        if len(sheets) > 1:
            m.drawing_no = f"{meta.drawing_no}-{k}"
        m.scale = sh.scale
        m.notes = [n for n in sh.notes if not any(n in x for x in meta.notes)] + list(meta.notes) + \
                  ["All dimensions are in metres unless noted; layer thicknesses in mm."]
        d.title_block(m, sh.heading)
        out.append((sh.title, d.doc))
    return out


def build_doc(template_id: str, params: dict, meta: Meta | None = None):
    return build_docs(template_id, params, meta)[0][1]


def _cfg():
    from ezdxf.addons.drawing import config
    return config.Configuration(background_policy=config.BackgroundPolicy.WHITE, lineweight_scaling=1.0, min_lineweight=0.18)


def _svg(doc) -> bytes:
    from ezdxf.addons.drawing import Frontend, RenderContext, layout, svg
    be = svg.SVGBackend()
    Frontend(RenderContext(doc), be, config=_cfg()).draw_layout(doc.modelspace())
    page = layout.Page(420, 297, layout.Units.mm, margins=layout.Margins.all(5))
    return be.get_string(page, settings=layout.Settings(fit_page=True)).encode("utf-8")


def _pdf(docs: list) -> bytes:
    """All sheets as one A3 landscape PDF, a page per sheet."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from ezdxf.addons.drawing import Frontend, RenderContext
    from ezdxf.addons.drawing.matplotlib import MatplotlibBackend
    from matplotlib.backends.backend_pdf import PdfPages

    buf = io.BytesIO()
    with PdfPages(buf) as pdf:
        for doc in docs:
            fig = plt.figure(figsize=(16.54, 11.69))
            ax = fig.add_axes([0.02, 0.02, 0.96, 0.96])
            Frontend(RenderContext(doc), MatplotlibBackend(ax), config=_cfg()).draw_layout(doc.modelspace(), finalize=True)
            pdf.savefig(fig, facecolor="white")
            plt.close(fig)
    return buf.getvalue()


def _dxf(doc) -> bytes:
    s = io.StringIO()
    doc.write(s)
    return s.getvalue().encode("utf-8")


def render_set(template_id: str, params: dict, meta: Meta | None = None,
               formats: tuple[str, ...] = ("dxf", "svg", "pdf")) -> dict:
    """The drawing set: {"sheets": [{"title", "dxf"?, "svg"?}], "pdf"?: one PDF with every sheet}."""
    docs = build_docs(template_id, params, meta)
    out: dict = {"sheets": []}
    for title, doc in docs:
        sh: dict = {"title": title}
        if "dxf" in formats:
            sh["dxf"] = _dxf(doc)
        if "svg" in formats:
            sh["svg"] = _svg(doc)
        out["sheets"].append(sh)
    if "pdf" in formats:
        out["pdf"] = _pdf([doc for _, doc in docs])
    return out


def render(template_id: str, params: dict, meta: Meta | None = None, formats: tuple[str, ...] = ("dxf", "svg", "pdf")) -> dict[str, bytes]:
    """First sheet's DXF and SVG, and the PDF of the whole set."""
    rs = render_set(template_id, params, meta, formats)
    out = {k: v for k, v in rs["sheets"][0].items() if k != "title"}
    if "pdf" in rs:
        out["pdf"] = rs["pdf"]
    return out


def template_catalog() -> list[dict]:
    """Template ids, descriptions and JSON schemas: what the agent sees."""
    return [dict(id=t.id, title=t.title, description=t.description, schema=t.Params.model_json_schema()) for t in TEMPLATES.values()]
