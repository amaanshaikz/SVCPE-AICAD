# Competitor Landscape: AI / Automation for Design → Quantities → Estimate → DPR

_16 Dec 2026. Part 3 of the research (Part 1: industry-research.md, Part 2: autocad-automation-and-design-inputs.md)._

**Question:** Is there any AI, startup or company that takes basic inputs, designs the road or bridge, works out quantities and the SOR-based estimate, and assembles the DPR for a survey/consultancy firm to review?

**Short answer: no verified product does the whole chain for Indian consultancies today.** Several players cover one or two pieces. One government-funded project (Tagbin for DoNER) and one vendor (EDApro) claim parts of the end-to-end vision, but neither has public proof that it works on real projects.

---

## 1. Closest to the full vision (watch these)

| Player | What they do / claim | Side | Status | Threat level |
|---|---|---|---|---|
| **Tagbin Services** (IndiaAI Mission work order, for DoNER) | AI DPR creation + analysis framework: trained on central/state DPR templates, maps cost components to SOR, generates BOQ and cost abstracts, "concept-level engineering", GFR compliance checks. Claims DPR time cut from 3–6 months to weeks. | **Government** (helps a ministry create and check DPRs) | Work order announced Mar 2026; no evidence of delivery yet. "National DPR stack / SaaS for states" is an aspiration. | **High (strategic).** If states adopt it, departments may generate concept DPRs themselves. It is concept-level, not detailed engineering design, though. |
| **EDApro** (edapro.ai) | Agentic AI for highways: geometry, material estimates, structural design, BoQ and cost estimates at inception/feasibility stage, NHAI feasibility and DPR inception reports. Claims ~90% faster preliminary design. | Consultants / contractors | Known only from a marketing whitepaper. Its highways page returned 404 and no company details were found. **Unverified.** | Medium; validate if it really exists |
| **InfraLens** (infralens.in) | Free web toolkit for Indian civil engineers: IS/IRC code search with "Ask AI", design calculators, SOR directory (CPWD DSR 2023, MoRTH SDB, state PWD), BOQ Builder (58 templates, DSR rates), and a **parametric CAD library** (box culvert per IRC SP 13, pavement cross-section per IRC 37/58 with per-km quantities, footings, retaining walls; DXF + PDF + BBS). | Individual engineers | Live, free, no signup; anonymous "infrastructure analyst"; some inconsistencies on the site | Medium: overlaps your Level 1 design and BOQ ideas, but has **no project data model and no DPR**. Could also be a source of ideas or a partner. |

## 2. Government's own AI (the review side)
- **NHAI AI Cell:** in-house **DPR Analyzer** that checks Schedule B/C quantities and specifications against IRC codes, plus *Margsarthi*, an assistant trained on circulars and codes. AI drawing review is under development.
  → Departments are starting to **check DPRs with AI**. Consultant output will be machine-reviewed, so a tool that produces clean, consistent, code-referenced DPRs becomes more valuable.
- **DPR-Guardian AI** (open source, from an NHAI Innovation Hackathon): validates BOQ arithmetic, duplicate BOQ codes and quantity variances across documents. It validates; it doesn't generate.
- **Policy signal:** Transport Minister Gadkari publicly urged AI in highway DPR preparation, citing poor consultant DPR quality.

## 3. Design-software incumbents (detailed design, but no Indian estimate or DPR)
| Tool | Covers | Gap for your client |
|---|---|---|
| **Autodesk Civil 3D + India Country Kit** | Road/rail design with IRC-based standards, templates, quantity takeoff | Expensive, needs skilled operators, no SOR estimate or DPR assembly |
| **Bentley OpenRoads (MXRoad), OpenBridge, LEAP Bridge (IRC support)** | Road and bridge design, plans, quantities | Same |
| **Trimble Quantm** | Automatically compares thousands of alignment options, with cost (earthworks, structures, land, pavement) | Route planning only; big-project pricing |
| **Aagento** | AI alignment optimisation with instant cut/fill and BOQ from the optimised profile | Alignment only; not Indian SOR/DPR-specific |
| **SierraSoft Roads, AGTEK Highway** | BIM road design with live quantities; highway takeoff | Foreign, no Indian SOR/DPR |
| **Allplan (bridges), Osdag/OsdagBridge (IIT Bombay, free, steel bridges, IRC 5)** | Parametric bridge modelling and detailing | Design only |

## 4. Indian estimating tools (estimate only, legacy)
- **Ojasvi, Road-Master / Road-Quant, "Road Estimator"** (≈₹60k), DSR Analyzer Excel workbooks: SOR-based estimates, rate analysis, road earthwork from survey data. Desktop software, no design, no DPR, no AI.
- **DIGIT Works / MuktaSoft** (open-source government platform): SOR and rate-analysis modules for ULB estimates. It's used by departments, not sold to consultants.

## 5. AI drawing-to-BOQ tools (building focus, not roads or DPRs)
From a Nov 2026 Indian roundup: **CivilOS** (PDF/DWG measurement, IS 1200, CPWD DSR 2023; free tier), **SiteSetu** (managed BOQ service, from ₹2,500), **DesignDrafter**, **Bid India Drawing Intelligence**, **Infiny** (EPC/infra takeoff), **Quantiify**, plus global **Kreo** (~US$2,100/user/yr), **Togal.AI** (~US$299/user/month), **Autodesk Forma Takeoff**. They extract quantities from **existing drawings**. They don't **create the design**, and most are aimed at buildings and MEP.

## 6. Ecosystem and funding signals
- **Rodic Consultants** (a large Indian infrastructure consultancy) announced a **₹200 crore fund for AI-in-infrastructure startups** and runs the **Rodic × NASSCOM InfraAI Innovation Challenge** (launched Aug 2026, ₹30 lakh in prizes) → a possible funding or pilot route.
- Indian construction-tech funding in 2026 is down sharply versus 2025 (Tracxn reports ~$42M through Nov), so the space isn't crowded with well-funded players.
- Road-AI startups such as **RoadVision AI** and **HanuAI** focus on **condition surveys and maintenance**, not DPR creation. They could be partners for survey input data.

---

## 7. The gap (your opening)

```
                 Survey    Design    Quantities   SOR estimate   BOQ    DPR / tender docs   Review
Civil 3D/Bentley   ·         ███        ██            ·           ·            ·              ·
Quantm/Aagento     ·         ██(align)  ██            ·           █            ·              ·
InfraLens          ·         █ (std)    █             █(DSR)      █            ·              ·
Ojasvi/Road Est.   ·         ·          ██            ███         ██           ·              ·
Drawing-to-BOQ AI  ·         ·          ███           █           ██           ·              ·
Tagbin (planned)   ·         █(concept) ·             ██          ██           ██             ██
NHAI Analyzer      ·         ·          ·             ·           ·            ·              ███
EDApro (claimed)   ·         ██         ██            ██          ██           █              ·
─────────────────────────────────────────────────────────────────────────────────────────────────
YOUR SOLUTION      import    ███        ███           ███         ███          ███            self-check
```

**No one offers a single project data model that runs from survey input → parametric design → quantities → state SOR estimate → BOQ → DPR volumes and tender documents, in each department's format, with an engineer-review step.** The players nearest to that are either government-side and concept-level (Tagbin), unverified (EDApro), or free point tools (InfraLens).

**Ways to differentiate:**
1. **Built for mid and small consultancies and state/PMGSY work**, not just NHAI megaprojects.
2. **Multi-state SOR engine with yearly updates**: the hardest data moat to copy.
3. **Department format packs** (PWD, PMGSY/OMMAS, NHAI, ULB) for estimates, BOQ and DPR volumes.
4. **Traceability:** every quantity is linked to its drawing, section and code clause, which matters now that NHAI reviews DPRs with AI.
5. **"Engineer-in-the-loop":** the AI drafts and the engineer reviews and signs. This keeps liability where the rules put it.

**Risks:**
- Government building its own tools (Tagbin, NHAI AI Cell) could shrink the concept-DPR market.
- Incumbents (Autodesk, Bentley) could add India estimate/DPR layers.
- SOR data upkeep is ongoing work.
- Professional liability for generated designs.

---

## Sources
- Business Standard, Gadkari on AI in DPRs: https://www.business-standard.com/india-news/ai-should-be-used-in-preparation-of-project-report-for-highways-gadkari-125082001433_1.html
- SMEStreet, Tagbin IndiaAI DPR framework: https://smestreet.in/sectors/tagbin-wins-indiaai-mission-project-for-ai-dpr-framework-11183247
- EDApro whitepaper (via smartechedge): https://smartechedge.com/uploads/products/engineering-infrastructure/whitepaper_1780082710647_zhveqd.pdf
- EDApro highways page (404 at time of check): https://www.edapro.ai/solutions/highways
- InfraLens: https://infralens.in/ , CAD library: https://www.infralens.in/cad-library
- DPR-Guardian AI: https://github.com/soham10667/DPR-Guardian-AI
- Construction World, NHAI in-house AI: https://www.constructionworld.in/transport-infrastructure/highways-and-roads-infrastructure/nhai-uses-in-house-ai-to-flag-highway-project-issues/93482
- ConstructionPlacements, AI drawing-to-BOQ tools in India: https://www.constructionplacements.com/ai-drawing-to-boq-software-india/
- Trimble Quantm: https://construction.trimble.com/en/products/quantm
- Aagento: https://aagento.com/ai-railway-highway-alignment-design
- SierraSoft Roads: https://www.sierrasoft.com/en/products/roads/
- AGTEK Highway: https://agtek.com/products/highway/
- Infycons Road Estimator: https://infycons.com/road-estimator/
- Bentley LEAP Bridge India: https://DOCS.BENTLEY.COM/LiveContent/web/LEAP CONBOX INDIA Help-v4/en/GUID-AF9B658D-58BA-4AF9-8AEA-CB37F1399B86.html
- Autodesk Civil 3D India: https://www.autodesk.com/in/campaigns/ckforcivil3d
- Osdag (FOSSEE): https://static.fossee.in/fossee/reports-2025/Reports-SLI-Autumn-2025/Osdag/Autumnterm_report%20-%20Arushi%20Sinha.pdf
- Business Today, AI startups in infra: https://www.businesstoday.in/technology/artificial-intelligence/story/beyond-chatbots-how-ai-startups-could-transform-indias-roads-railways-and-infrastructure-570369-2026-11-30
- YourStory, Rodic ₹200 cr fund: https://yourstory.com/2026/11/rodic-consultants-proposes-rs-200-cr-fund-ai-infrastructure
- Tracxn, Indian construction tech: https://tracxn.com/d/explore/construction-tech-startups-in-india/__z4sBCAuTmcNlmds3ooQE0OwSNrSv9kCI8MTQ12h1BGc
- YourStory, HanuAI: https://yourstory.com/2025/11/delhi-startup-hanuai-road-maintenance-with-ai
- Inc42, RoadVision AI: https://inc42.com/startups/how-roadvision-ai-wants-to-change-road-infra-management
