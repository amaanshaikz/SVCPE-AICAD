# AutoCAD Automation and Design-Generation Inputs

_16 Dec 2026. Part 2 of the research. Part 1: industry-research.md._

---

## Part A. How AutoCAD automation works

### A.1 The core idea
A DWG file is a database of **entities** (lines, polylines, arcs, text, dimensions, blocks, hatches) organised into **layers**, **blocks**, **layouts** (sheets) and **styles**. "Automating a drawing" means writing a program that creates those entities (with coordinates computed from your inputs), instead of a person drawing them.

You can do this in two very different ways:

| Approach | Needs AutoCAD installed? | What you produce |
|---|---|---|
| **A. Drive AutoCAD itself** (plug-in / scripting) | Yes (Windows) | DWG made by the real AutoCAD, with full access to its features |
| **B. Write the drawing file directly** (library) | No | DXF (open text/binary format), openable in AutoCAD and every CAD viewer |

### A.2 The AutoCAD APIs (approach A)

| API | Language | Runs where | Good for | Limits |
|---|---|---|---|---|
| **AutoLISP / Visual LISP** | LISP | Inside AutoCAD (most platforms; Visual LISP is Windows only) | Quick scripts, small tools, many Indian firms already have some | Hard to maintain; weak for big logic or databases |
| **Script files (.scr)** | AutoCAD command text | Inside AutoCAD | Replaying a fixed list of commands | No logic, brittle |
| **ActiveX / COM Automation** | VBA, Python (pywin32), C#, VB | External process drives AutoCAD | Simplest way to control AutoCAD from Python/Excel | Windows only, slow for thousands of entities, runs the AutoCAD UI |
| **.NET API (C# / VB.NET)** | C# | Plug-in DLL loaded into AutoCAD | **The main professional route.** Full access to the database, fast, supports custom commands, palettes, forms | Windows only; must be built per AutoCAD version (year releases) |
| **ObjectARX (C++)** | C++ | Plug-in inside AutoCAD | Lowest level, highest performance | Hard; rarely needed here |
| **Autodesk Platform Services (APS) Design Automation for AutoCAD** | .NET plug-in, run in Autodesk's cloud | Cloud (no desktop needed) | Batch/web-triggered generation, e.g. a web app that returns a DWG | Cloud costs, ties you to Autodesk; I did not verify current pricing or limits |
| **AutoCAD Core Console (accoreconsole.exe)** | Runs scripts and plug-ins headless | Windows machine with AutoCAD | Batch jobs on a server with a desktop licence | Needs a licence on that machine |

### A.3 Direct file generation (approach B)
- **ezdxf** (Python, MIT licence) creates and edits DXF with no AutoCAD. Output versions range from R12 to AutoCAD 2018 format. It runs on any OS and has layers, blocks, polylines, hatches, dimensions, text, layouts (paper space) and viewports.
- **ODA (Open Design Alliance) Teigha / Drawings SDK** can write real DWG, but it needs a paid membership.
- DXF is converted to DWG by AutoCAD itself, Autodesk's free **DWG TrueView**, or LibreCAD/ODA converters.

### A.4 What the code actually looks like (idea only)
```python
# approach B (ezdxf): draw a road centreline and a culvert outline
import ezdxf
doc = ezdxf.new("R2018")
msp = doc.modelspace()
doc.layers.add("CENTRELINE", color=1)
msp.add_lwpolyline([(0,0), (100,0), (200,20)], dxfattribs={"layer": "CENTRELINE"})
msp.add_text("CH 0+000", dxfattribs={"insert": (0,-5), "height": 2.5})
doc.saveas("road.dxf")
```
The AutoCAD .NET equivalent opens a transaction, gets the block table record of model space, creates a `Polyline`, sets its layer, appends it to the record and commits. Same idea, more code.

### A.5 Civil 3D is a separate, richer API
Plain AutoCAD only knows "dumb" geometry. **Civil 3D** (AutoCAD + civil engineering objects) understands **surfaces (TIN), alignments, profiles, corridors, assemblies, sample lines, cross-sections, pipe networks and quantity takeoff**. It has its own .NET API for creating and editing those objects. **OpenRoads/MXRoad** (Bentley) is the main alternative for highway work in India.

Choice for your build:
- **Use plain AutoCAD or DXF** if the system generates drawings itself from computed geometry (recommended starting point; no ~₹ lakh licences per seat, and works anywhere).
- **Use Civil 3D API** only if clients already use Civil 3D and want native alignment/corridor objects they can edit.

### A.6 Recommended architecture
```
Inputs (form / Excel / survey file)
        │
        ▼
 Design engine (Python or C#): rules + IRC formulas + geometry
        │             │
        ▼             ▼
 Quantities/BOQ    Drawing generator (ezdxf, or AutoCAD .NET)
        │             │
        ▼             ▼
 Estimate Excel    DXF/DWG + PDF sheets
```
**Key principle:** design logic and geometry live in your own engine, in a data model. The CAD file is only one *output* of it. That way quantities, BOQ and drawings always agree, because they come from the same numbers (this removes the manual survey→quantities→BOQ mismatch from Part 1).

---

## Part B. Inputs needed to generate a design (basic → advanced)

Think of it as levels. Each level adds inputs and unlocks a more complete output. The levels build on each other, so start at Level 1.

### Level 0: Project metadata (always)
| Input | Example | Used for |
|---|---|---|
| Project name, work ID, department, location (state, district, village) | "Improvement of X–Y road", PWD R&B | Title blocks, report headers |
| Client format / template choice | PMGSY, PWD, NHAI | Sheet layout, naming, BOQ format |
| Applicable SOR (state, year) | Maharashtra SOR 2025-26 | Rates |
| Unit system, scale, sheet size, drawing standards | 1:1000 H, 1:100 V, A1 | Layout |
| Layer and symbol standard | Client's CAD standard | Output consistency |

### Level 1: Basic: standard-section drawings (no survey needed)
Output: typical cross-sections, simple culvert/drain drawings, quantities per running metre.

| Input | Examples |
|---|---|
| Road class | NH / SH / MDR / ODR / VR (rural PMGSY) |
| Terrain | Plain / rolling / hilly |
| Design speed | 40, 60, 80 km/h |
| Carriageway width, number of lanes | 3.75 m single lane, 7 m two lane |
| Shoulder type and width | 1.5 m paved / 1.0 m earthen |
| Formation width, side slopes, camber | 12 m, 2:1, 2.5% |
| Pavement composition (layer thicknesses) | GSB 200, WMM 250, DBM 70, BC 40 |
| Drain type and size | Lined/unlined, trapezoidal |
| Road length | 5.2 km |

From these you can produce: typical cross-section (TCS) drawings and rough per-km quantities and cost.

### Level 2: Intermediate: alignment and chainage-wise design (needs survey)
Output: plan & profile, longitudinal section, chainage-wise cross-sections, earthwork quantities.

| Input | Format | Notes |
|---|---|---|
| **Survey points** (E, N, Z, code) | CSV from Total Station / DGPS / drone | Raw topographic data |
| Or ready **cross-section data** | Chainage, offset, RL pairs | Common from field surveys |
| Existing road features | Edge of carriageway, centreline, trees, structures, utilities | Coded points or layers |
| **Horizontal alignment** | Tangents + curves (PI coordinates, radius, transition lengths) | From survey or a design decision |
| **Vertical alignment** | PVIs, grades, vertical curve lengths | Design speed drives min K values |
| Chainage interval | 10 m / 20 m / 25 m | Section spacing |
| Existing ground levels at each chainage | From the survey TIN or sections | Cut/fill calc |
| Super-elevation and widening rules | IRC:73 / IRC:SP:73 / SP:20 tables | Applied on curves |
| Land boundary (ROW) | Width, plot lines | Land acquisition plan |

Computations: sight distance and curve checks, formation level, cut/fill areas per section, earthwork volumes (average end area / prismoidal), mass haul diagram.

### Level 3: Advanced: structural and hydraulic design inputs
Output: culvert and bridge GADs, reinforcement drawings, design reports.

**Hydrology (for every cross-drainage structure):**
| Input | Source |
|---|---|
| Catchment area, slope, land use | Toposheet, DEM, field |
| Rainfall data (intensity–duration) | IMD, regional reports |
| Design discharge method | Rational / Dicken's / Ryve's / unit-hydrograph |
| HFL, LWL, flow velocity, silt factor | Field enquiry, observations |
| Scour depth | Lacey's method (IRC:5) |

**Geotechnical:**
| Input | Source |
|---|---|
| Borehole logs (depth, soil type, SPT N) | Sub-soil investigation |
| Safe bearing capacity / rock level | Lab + field tests |
| Soil CBR (subgrade), plasticity, density | Lab tests |
| Water table | Boreholes |

**Structural (bridges and culverts):**
| Input | Examples |
|---|---|
| Structure type | Box culvert, slab culvert, pipe culvert, T-beam bridge, voided slab |
| Span arrangement | Number of spans, span lengths, skew angle |
| Carriageway on bridge, footpath, crash barrier | 7.5 m + 2 × 0.5 m |
| Loading | IRC Class A / 70R / Class AA, braking, wind, seismic zone |
| Materials | M30/M35 concrete, Fe500 steel, cover |
| Foundation type and level | Open / pile, founding level |
| Bearings, expansion joints, wearing coat | Types and thicknesses |
| Code editions to apply | IRC:5, IRC:6, IRC:112 (check edition) |

**Pavement design:**
| Input | Source |
|---|---|
| Design traffic (MSA) | Traffic survey, growth rate, VDF, design life |
| Subgrade CBR | Lab |
| Material properties | Lab or standard values |
| Code | IRC:37 (flexible), IRC:58 (rigid), IRC:SP:72 (rural) |

### Level 4: Full-package (automation at scale)
| Input | Purpose |
|---|---|
| Utility and land-acquisition data | Shifting plans, LA schedule |
| Traffic management and safety (signs, markings, crash barriers) | Safety drawings, BOQ items |
| Material sources: quarry/borrow locations and lead distances | Rate analysis (lead charges) |
| Rate library (SOR + Standard Data Book + market quotes) | Rate analysis and BOQ |
| Escalation, contingency, GST, centage rules per department | Abstract of cost |
| Phasing and work programme | Schedule, bar chart |
| Department comments and revisions | Re-generation after queries |
| Quality/rating requirements of the RFP | Report volumes and checklists |

### Level summary

| Level | Needs survey? | Outputs | Effort to automate |
|---|---|---|---|
| 0 | No | Title block, sheet setup | Very low |
| 1 | No | Typical sections, standard drawings, rough quantities | Low (good first MVP) |
| 2 | Yes | Plan/profile, cross-sections, earthwork, road BOQ | Medium |
| 3 | Yes + investigations | Culvert/bridge drawings, structural design | High; needs a qualified engineer to validate every rule |
| 4 | Yes + commercial data | Full DPR, tender package, BOQ in each format | Highest; mostly integration and templates |

---

## Part C. Practical guidance

1. **Start with standard, repeatable structures:** pipe/slab/box culverts, typical road sections, drains, retaining walls. These follow MoRTH/MoRD standard drawings, so rules are clear and the volume of repeated work is high.
2. **Parametric blocks beat free-form drawing.** Define each structure as a function of a few parameters (span, height, skew, cover). The same function gives the drawing, the bar bending schedule and the quantities.
3. **Keep the engineering rules in data, not code:** tables of IRC limits, code clauses, pavement catalogues and standard sections in JSON/YAML/DB, versioned by code edition.
4. **Every output needs an engineer's sign-off.** Generated design is a draft. Structural design in particular carries professional liability, so design checks, assumptions and code references must be printed in the output.
5. **Input quality limits output quality.** Most CAG-reported failures came from poor surveys. Validate survey input (outlier levels, chainage gaps, duplicate points) before generating.
6. **Match each department's CAD standard.** Layer names, text heights, title blocks and sheet numbering are checked by departments, so make them configurable templates.

---

## Open questions for the client (design side)
1. Which CAD do they use: plain AutoCAD, Civil 3D, MX/OpenRoads, or BricsCAD/others? Which version?
2. Do they hand over DWG, PDF, or both? Any department-mandated layer/title-block standards?
3. Which structure types do they draw most often (culverts? minor bridges? roads only)?
4. Do they have survey data in CSV/Excel, or only drawings/PDFs?
5. Who is the sign-off engineer, and which checks must be shown in the output?
6. Is a Windows desktop tool OK, or do they want a web app?
7. Can they share 3–5 existing drawing sets (DWG) and the matching estimates?

---

## Sources
- Autodesk, AutoCAD .NET API overview: https://help.autodesk.com/cloudhelp/2025/FRA/OARX-DevGuide-Managed/files/GUID-390A47DB-77AF-433A-994C-2AFBBE9996AE.htm
- Autodesk, ActiveX Automation: https://help.autodesk.com/cloudhelp/2025/ENU/AutoCAD-Customization/files/GUID-2090E4E8-9AE0-4E01-B5EB-0843A30EB0E9.htm
- Autodesk, customization platform support: https://help.autodesk.com/cloudhelp/2025/ENU/AutoCAD-Customization/files/GUID-E6429154-36DF-4D84-8ABC-9FCA15B66158.htm
- APS AutoCAD API: https://aps.autodesk.com/developer/overview/autocad
- Civil 3D APIs: https://help.autodesk.com/cloudhelp/2017/ENU/Civil3D-DevGuide/files/GUID-1FC5774A-14EB-48CC-8A0A-FA983E8B9703.htm
- ezdxf docs: https://ezdxf.readthedocs.io/
- Codes referenced (IRC:5, IRC:6, IRC:112): https://morth.gov.in/sites/default/files/Design_and_General_Features_for_bridge_structures.pdf

_Not verified in this round: APS Design Automation pricing/limits, current Civil 3D API class names, ODA licensing terms, and the exact IRC clause values used in the input tables. Check these before building._
