# Survey & Engineering Consultancies for Government Infrastructure in India — Industry Picture

_Research notes, 16 Dec 2026. Purpose: understand the client's world before designing a solution._

---

## 1. What these companies are

Firms that do the **pre-construction engineering** for public works: they survey the site, design the road/bridge/drain/building, work out quantities and cost, and package everything into documents the government uses to sanction money and call tenders. The main output is the **DPR (Detailed Project Report)**, or for smaller works a **detailed estimate + drawings + tender documents**.

### Tiers in the market

| Tier | Who | Typical work |
|---|---|---|
| **Large national consultants** | Multi-state firms with hundreds of engineers (often also Independent Engineer / Authority Engineer roles) | NHAI / MoRTH / NHIDCL highway DPRs, large bridges, expressways |
| **Mid / regional firms** | 10–100 people, empanelled with one or a few state PWDs, often started as a survey outfit or testing lab and grew into design | State highways, district roads, PMGSY rural roads, minor/major bridges, ULB works |
| **Small survey + estimate shops / individual licensed engineers** | 2–15 people | Topo surveys, estimates for PWD divisions, panchayats, municipalities; estimates and bid prep for **contractors** |
| **Contractor tender cells** | In-house teams at construction firms | Reading the department's BOQ, rate analysis to price bids, RA bills |

_Your client (a "survey company making estimates/designs for government contracts") most likely sits in the **mid / small tier**. That tier is the least digitised and the most dependent on Excel and Word templates._

### Who pays them
- **Central:** MoRTH, NHAI, NHIDCL (national highways); Railways; CPWD (buildings)
- **State:** PWD Roads & Buildings, Rural Works Dept, Water Resources / Irrigation, Public Health Engg
- **Rural:** PMGSY through SRRDAs / PIUs; rural road DPRs are uploaded to **OMMAS**
- **Urban:** Municipal corporations, ULBs, Smart City SPVs, development authorities
- **Schemes:** Jal Jeevan Mission, AMRUT, MGNREGA-linked works and others
- **Private:** Contractors who need estimates, rate analysis, bid BOQs and bills

---

## 2. How they get work

- **QCBS RFPs:** technical plus financial scoring. MoRTH has issued a standard DPR RFP (Feb 2024, revised 29 Sep 2025 after public comments in mid-2025). Bids are scored on firm experience and **key personnel** CVs (highway engineer, bridge engineer, senior survey engineer, geotech/material engineer, traffic & safety expert).
- **MoRTH ended central empanelment in 2018.** Work is now awarded project by project. Consultants and their personnel are tracked on **INFRACON** (infracon.nic.in), and the new RFPs refer to a **DPR rating** for consultants.
- **States still empanel** consultants by class and value. Haryana, for example, asks for proof of survey equipment (Total Station, GPS, drone).
- **Bids are submitted online** on CPPP (eprocure.gov.in) or state e-procurement portals, using a Class-III DSC.
- **Fees are tight.** One news report puts the average DPR fee at about **₹1 lakh per km**, and the Ministry is reportedly considering ₹5 lakh/km with fixed-cost award to stop low-ball bids. Payment is milestone-based (inception → feasibility → draft DPR → final DPR), and part of the fee can be held back until later stages.
- **The consultant is liable.** RFPs make the consultant fully responsible for the accuracy of data, design and BOQ.

---

## 3. The end-to-end workflow (where the "templates" come from)

```
Inception ─► Recon ─► Field surveys ─► Investigations ─► Design ─► Drawings
   ─► Quantities ─► Rate analysis ─► Estimate/BOQ ─► DPR + Tender docs
   ─► Dept scrutiny & approval (AA/TS) ─► (optional) bid support, supervision, bills
```

| Stage | What happens | Typical output / format |
|---|---|---|
| **Inception** | Scope, methodology, team, schedule | Inception report (Word) |
| **Field survey** | Topography with Total Station, DGPS, auto level; increasingly **drone photogrammetry & LiDAR** (MoRTH now expects LiDAR or better for NH DPRs) | Raw points (CSV/DXF), chainage-wise levels, L-section and cross-section data |
| **Other surveys** | Traffic counts (classified volume count, O-D, axle load), road inventory, pavement condition, utilities, land and structures (for land acquisition) | Excel survey sheets |
| **Investigations** | Soil/CBR, material sources (quarries, borrow areas, lead distances), sub-soil boring for bridges, hydrology (catchment, HFL, design discharge, scour) | Lab reports, hydraulic calcs |
| **Design** | Geometric (alignment, profile), pavement (IRC:37 flexible, IRC:58 rigid, IRC:SP:72 rural low-volume), drainage, bridges and culverts (IRC:5, IRC:6 loads, IRC:112 concrete, 100-yr design life for NH bridges), road safety | Design reports; Civil 3D / OpenRoads (MX) / STAAD / MIDAS files |
| **Drawings** | Plan & profile, typical cross-sections, GADs, structural drawings, junctions | AutoCAD sheets |
| **Quantities** | Earthwork from cross-sections (cut/fill per chainage), pavement layers × length × width, structure quantities (concrete, steel, formwork), cross-drainage | Excel "detailed measurement" sheets |
| **Rate analysis** | Item rates from the **applicable Schedule of Rates**. Items not in the SOR are analysed from the **Standard Data Book** (labour + material + machinery + overheads + profit), with lead/carriage charges added. | Rate analysis sheets |
| **Estimate** | Detailed estimate → **Abstract of cost** + centages (contingencies, QC, work-charged establishment, GST, escalation, LA and utility shifting costs) | Abstract & detailed estimate (Excel/PDF) |
| **Tender package** | NIT, ITB, GCC/SCC, technical specifications (MoRTH Specs for Road & Bridge Works, 5th Rev.), **BOQ** (item / percentage-rate), drawings | Word/PDF + BOQ Excel in the portal's format |
| **Approval** | Department checks (often several query rounds) → Administrative Approval & Technical Sanction | Revised versions, compliance reports |
| **Post-award (optional)** | Bid evaluation support, supervision, measurement book, RA bills, deviation statements | MB/bill formats |

---

## 4. The reference data they depend on

- **Schedules of Rates (SOR)**: every state and department has its own, revised roughly **every year** (PWD R&B, irrigation, PHED, rural roads). Material rates are often exclusive of GST, and carriage is accounted separately, so these rules change from SOR to SOR.
- **CPWD DSR + DAR (Analysis of Rates)**: the Delhi Schedule of Rates, used for buildings and as a fallback for items a state SOR lacks (often with a cost index or multiplier).
- **MoRD Standard Data Book for Rural Roads** (IRC/NRIDA): used for PMGSY SORs. **MoRTH Standard Data Book**: used for highways.
- **Codes and specifications:** IRC codes (IRC:5, 6, 37, 58, 112, SP:72, SP:73 and others), MoRTH Specifications (5th Rev.), IS codes, CPWD specs.
- **Department-specific formats:** PMGSY/OMMAS DPR formats; NHAI/MoRTH DPR volume structure (Vol I main report, Vol II design report, Vol III materials, Vol IV drawings, Vol V cost estimate, Vol VI tender docs, etc.); state PWD estimate formats.
- **Non-SOR items:** rates from market quotations, which need three quotes and justification.

---

## 5. Tools they use today

| Purpose | Tools |
|---|---|
| Survey processing | Total station / DGPS vendor software, drone photogrammetry (Pix4D-type), LiDAR processing |
| Drafting & road design | **AutoCAD** (universal), Civil 3D (has Indian templates), **OpenRoads Designer / MXRoad** (≈₹10 lakh licence) |
| Structural | STAAD.Pro, MIDAS Civil, in-house Excel design sheets |
| Quantities & estimates | **MS Excel (dominant)**, low-cost Indian estimate software (Ojasvi, Road-Master/Road-Quant, "Road Estimator" ≈₹60k, DSR Analyzer workbooks) |
| Reports & tender docs | MS Word templates copied from the last similar project |
| Government side | OMMAS (PMGSY), state e-procurement, government estimating platforms such as DIGIT Works / MuktaSoft (SOR and rate-analysis modules for ULBs) |

**What this means:** the real "system" at most mid and small firms is **a folder of Excel and Word templates from past projects**, re-linked by hand for each job.

---

## 6. Pain points (evidence + inference)

**From audits and reports (evidence):**
- CAG audits repeatedly link cost overruns and wrong quantities to **DPRs not based on proper field surveys**, outdated survey data, and estimates made by escalating old figures.
- In the Bharatmala audit, DPRs were not appraised properly, and a parliamentary panel criticised consultants' DPR quality.
- Revisions are big: the Yettinahole project cost nearly doubled across DPR revisions, partly because each revision was re-based on a newer SOR.

**Operational (inferred from the workflow; check these with the client):**
1. **SOR churn.** A new SOR every year, per state, per department. Re-pricing an old estimate means editing hundreds of rows by hand.
2. **Broken chain from survey to cost.** Cross-section data → earthwork → pavement quantities → BOQ → abstract is linked by hand across Excel files, which is where most errors start.
3. **Template sprawl.** Each department wants its own format for estimate, abstract, BOQ and DPR volumes, so staff copy an old project and "find & replace". Stale numbers and names get left behind.
4. **Non-SOR rate analysis.** Repetitive Standard-Data-Book calculations with lead distances, done by hand.
5. **Rounds of department queries.** Every change has to flow through quantities → estimate → BOQ → report again, and version control is poor.
6. **Low fees, tight deadlines.** At around ₹1 lakh/km, productivity per engineer decides profit.
7. **Liability.** The consultant is responsible for BOQ accuracy, so mistakes cost money and reputation (and now the DPR rating).
8. **Knowledge sits in a few senior estimators' heads**, so it's hard to scale or train juniors.
9. **Bid preparation.** Assembling CVs, experience certificates and forms for each QCBS RFP is repetitive.

---

## 7. Where a solution could plug in (to be validated with the client)

1. **SOR library + rate engine.** Multi-state, multi-year SOR database; Standard-Data-Book rate analysis; lead/carriage calculator; one-click re-pricing to a new SOR.
2. **Survey-to-quantity pipeline.** Import total station / DGPS / drone cross-sections, compute earthwork and layer quantities by chainage, push them into the BOQ.
3. **Estimate builder.** Detailed estimate → abstract → centages → BOQ in each department's format (PWD, PMGSY, NHAI, CPWD, ULB).
4. **Document generator.** DPR volumes, NIT, tender documents and BOQ produced from one project data model, so nothing goes stale.
5. **Standard design templates.** Typical sections, culverts and minor bridges per IRC, with quantities derived automatically.
6. **Revision & query tracking.** A change log per department query, with diffs between estimate versions.
7. **Bid/QCBS support.** A library of personnel CVs, project experience and certificates for fast RFP responses.
8. **Contractor side (optional).** Bid pricing from the department BOQ, RA bills, measurement book.

---

## 8. Questions to ask the client before designing anything

1. Which **departments and states** do they mainly work for (NHAI/MoRTH, state PWD, PMGSY, ULBs, irrigation)? Which SORs do they use?
2. Do they work for **government departments, contractors, or both**?
3. What exactly do they mean by "templates": estimates/BOQ, DPR reports, drawings, tender documents, or all of them?
4. Typical project size and **number of projects per month**? Team size and roles?
5. Current tools: Excel only, or some estimating software? AutoCAD/Civil 3D/MX?
6. Which step takes the **most time** or causes the **most rework** today?
7. Do they need offline use, Hindi or regional-language output, or exact PDF formats per department?
8. Budget and preference: off-the-shelf customisation, or a custom web app?
9. Can they share **2–3 real past project folders** (estimate Excel, DPR, BOQ)? These would be the best input for designing the data model.

---

## Sources
- MoRTH RFP for DPR consultancy: https://morth.gov.in/sites/default/files/RFP_Document_for_DPR.pdf
- MoRTH revised DPR RFP (CCC 130.247): https://morth.nic.in/sites/default/files/1-CCC-130.247-%20DPR%20RFP.pdf
- MoRTH concept note on DPR RFP (2025): https://morth.nic.in/sites/default/files/circulars_document/1-SR-Invitation of Public comments on DPR RFP concept Note.pdf
- MoRTH 2023 amendment to DPR RFP: https://morth.gov.in/sites/default/files/comprehensive_compendium_circular/130.227-19.10.2023Final-Draft-Amendment-in-the%20-standard-RFP-document%20for%20DPR%20consultancy%20work.pdf
- MoRTH discontinuation of empanelment (2018): https://morth.gov.in/sites/default/files/comprehensive_compendium_circular/7520.37-14.08.2018%20SR-Discontinuation%20of%20Empanelment%20of%20Consultants%20for%20Highways%2C%20Bridges%20and%20Tunnel%20Projects%20opn%20NHs%20and%20other%20Centrally%20Sponsored%20schemes.pdf
- MoRTH mandatory DPR consultant course: https://morth.gov.in/sites/default/files/circulars_document/Mandatory course for DPR consultants - inviting nominations.pdf
- NHIDCL RFP: https://www.nhidcl.com/sites/default/files/tenders/tendors/uploads/68630/tendor/Final+RFP.pdf
- Haryana RFP for DPR roads: https://works.haryana.gov.in/HEWP_Login/documents/RFP-DPR-Roads.pdf
- Haryana RFP queries (buildings): https://works.haryana.gov.in/HEWP_Login/documents/RFP-Queries-annd-Replies-Buildings.pdf
- Uttarakhand DPR consultancy: https://urrda.uk.gov.in/files/DPRCONSULTANCY.pdf
- Assam SOR Rural 2017-18: https://pwdroads.assam.gov.in/sites/default/files/swf_utility_folder/departments/pwd_lipl_in_oid_3/menu/information_and_services/SOR_Rural_2017-18.pdf
- Arunachal SR 2018 Building: https://www.arunachalpwd.org/pdf/06092018/SR-2018-Building.pdf
- Chhattisgarh SOR: https://cgwrd.in/phocadownload/userupload/misopt/20250430_sor_other_pwd_building_2015.pdf
- DIGIT Works estimates spec: https://works.digit.org/platform/functional-specifications/estimates
- DIGIT SOR rate analysis: https://docs.digit.org/works/reference-implementations/muktasoft-v2.2/specifications/functional-requirements/product-requirements-document-v2.1/sor-rate-analysis
- CAG on OMMAS: https://cag.gov.in/uploads/download_audit_report/2016/Chapter_8_Online_Management,_Monitoring_and_Accounting_System.pdf
- IIT Kanpur tender (CPWD forms example): https://www.iitk.ac.in/iwd/file/2026/60-Civil-D2-2025-26/Tenderdocument.pdf
- Swarajya on Bharatmala CAG report: https://swarajyamag.com/infrastructure/faulty-dprs-irregularities-in-bharatmala-project-tenders-pointed-out-by-cag-report
- ThePrint on House panel & consultants: https://theprint.in/india/governance/house-panel-recommends-cag-audit-of-consultants-work-in-centres-flagship-bharatmala-project/2564506
- CAG reports: https://cag.gov.in/uploads/download_audit_report/2024/03_Executive-Summary-065cdab561be1e6.64616893.pdf , https://cag.gov.in/uploads/download_audit_report/2018/Part_2_Implementation_of_Projects_of_Report_No_6_of_2018_-_Performance_Audit_on_National_Projects_Ministry_of_Water_Resources,_River_Development_and_Ganga_Rejuvenation.pdf
- Construction World on DPR fee threshold: https://www.constructionworld.in/transport-infrastructure/highways-and-roads-infrastructure/govt-plans-5-fold-increase-in-dpr-contract-threshold/50843
- Indian Infrastructure on MoRTH project prep: https://indianinfrastructure.com/2016/08/12/morth-amends-project-preparation-process/
- MoRTH bridge design features: https://morth.gov.in/sites/default/files/Design_and_General_Features_for_bridge_structures.pdf
- MoRTH circular 1910.6 (standard superstructure codes): https://morth.nic.in/sites/default/files/1910-Circular-No.-1910.6%20.pdf
- J&K PWD bridge manual: https://jkpwdrb.nic.in/pdfs/bridgemanual_2021.pdf
- Construction World on software: https://www.constructionworld.in/articles/feature/No-Soft-Option/5811
- Autodesk Civil 3D India: https://www.autodesk.com/in/campaigns/ckforcivil3d
