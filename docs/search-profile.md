# Search profile — who this hunt is for

The pipeline was originally specced knowing only "GIS + New England + remote."
This document grounds it in the real search, synthesized from Max's Obsidian
vault (job-search notes, career ground truth, lane history) and his Indeed
profile. **Classifier lanes, worth scoring, and discovery sources should trace
back to this file.**

## Hard constraints

- **Cannot relocate.** Salem, MA base. **On-site and hybrid only within
  greater Boston** (decided 2026-11-26; Northborough, Johnston RI and Chicopee
  were too far). `worth.py` measures 30 miles from Salem and demotes on-site
  roles beyond it; the map still shows the rest of New England. "International" never
  means moving — it means *remote roles workable from Massachusetts*, wherever
  the employer sits.
- **Remote/hybrid ideal.** Remote anywhere. A posting that says "hybrid" and
  names a place is treated as on-site at that place, not as remote.
- **Salary floor: $65K** (flexible for strong fit; Indeed profile says $60K min).

## Lanes (from the documented job search, 150+ applications since Aug 2024)

| Lane | Status | Pipeline treatment |
|---|---|---|
| Municipal / public-sector GIS | **Active — deepest** | Boost. Town/city/county/regional-agency employers get a worth bonus. |
| GIS engineering / consulting | Active | Core. Environmental/civil consultancies (Geosyntec, TRC, …). |
| Data Analyst / BA / Data Science | Active | New lane: `data_analytics` category. SQL/R/Python + stats roles. |
| Planning / environmental / transportation | Active-adjacent | New lane: `planning_environment`. Urban/transportation/environmental planner + analyst roles (WSP-planner-type roles, CTPS, MPO work). |
| AI / full-stack / FDE / LLM / SaaS | **Active — own lane** | `ai_software` category + R4 resume. Shipped howe2math (SaaS) + TappyMaps; heavy LLM tooling. Engineering titles only (LLM/AI/ML/full-stack/SaaS engineer) — not SaaS sales. |
| Cleared GEOINT | **Constrained: MA-local only** | Do NOT chase national cleared roles. MITRE / MIT Lincoln Lab / Draper-type Lexington-area employers only. Intelligence-analyst titles classify under `data_analytics`. |
| Emergency management | **Active — own lane** | `emergency_management` category. B.S. Homeland Security (Intelligence Analysis), 10 FEMA ICS certs, Red Cross disaster planning. Covers preparedness, damage assessment, hazard mitigation, continuity, resilience, NG911. Federal home is USAJOBS series **0089** (FEMA Region 1 is in Boston). Recommends variant R1. |
| Utilities | **Active — own lane** | `utilities` category. Electric/gas/water/sewer/telecom run on spatial network data — outage management, asset management, distribution planning, vegetation management, fiber routing — and rarely say "GIS" in the title. Sector is open; **Eversource the employer is likely closed** (see below). |
| Business / operations analytics | Active-adjacent | Folded into `data_analytics`: business analyst, operations analyst, reporting/BI, site selection, market/location analytics. Justified by nearly 8 years hotel operations management, Jan 2015 – Aug 2022 (P&L, teams, stakeholders) plus current applied-stats work. |
| Insurance / risk analyst | **CLOSED** (4 full-interview rejections) | Excluded at the relevance gate: `risk analyst`, `catastrophe`, `underwriting`, `actuarial`. Carve-out keeps environmental risk (`flood risk`, `climate risk`) in the planning lane. |
| WSP (employer) | Effectively closed (4+ rejections) | Not registry-listed. |
| Eversource (employer) | Likely closed | Not registry-listed. |

### Discovery note (why Boston adjacent roles go missing)

The **classifier** knows these lanes; **discovery** is what fails for Boston
without keyed sources:

1. The ATS registry is geo-tech companies (Esri, Planet, ICEYE…) — almost none
   post Boston on-site planner / municipal / data-analyst roles.
2. NE consultancies + towns sit on Workday / NeoGov / custom boards with no
   public Greenhouse-style API, so they never enter the key-free funnel.
3. Broad remote "data" feeds (Jobicy `tag=data`) flood Meta/Reddit data jobs
   and crowd out planning — those feeds stay geo-gated.

Primary remedies (all complementary): **Adzuna** (indexes NeoGov/iCIMS/
consultancy boards), free APIs in `docs/free-job-apis.md` (JSearch / Jooble /
Findwork / CareerOneStop / The Muse), Google Programmable Search `site:` sweeps
(Indeed/LinkedIn/NeoGov/GISjobs — large query lists in
`config.SITE_SCOPED_QUERIES` / `SEARCH_QUERIES`, front-of-list first under
free-plan caps), Conservation Job Board HTML parse, and USAJOBS keyword ×
MA/Boston. Gmail alert ingestion is planned in `docs/gmail-job-feeds.md`.

`REMOTE_ELSEWHERE_CAP` is 250 so remote worldwide volume from these feeds is
not discarded after discovery. `AI_SOFTWARE_CAP` is 30 so Jooble's Boston AI
Engineer flood cannot bury GIS / planning in the exported map and queue.

## Titles that should always surface (Indeed preferred titles + sprint history)

GIS Analyst/Specialist/Technician/Coordinator, Geospatial Analyst, Geospatial
Intelligence Analyst, Cartographer, Photogrammetrist, Remote Sensing
Analyst/Technician, Data Analyst, Data Scientist, Intelligence Analyst,
Environmental Analyst, Transportation Analyst, Data Manager, Mapping Analyst,
GIS Developer/Engineer, Spatial Data Scientist, Urban/Regional/Transportation/
Environmental Planner, Community Development (GIS-flavored), LLM Engineer,
AI Engineer, Machine Learning Engineer, Full-Stack / SaaS Engineer, Forward
Deployed Engineer, Generative AI / MLOps roles (Boston or remote).

## Background that justifies the broader lanes

- M.S. Geo-Information Science (Salem State, 2025); B.S. Homeland Security —
  Intelligence Analysis (Daniel Webster).
- Current: Probability & Statistics educator; heavy applied stats (R), ML
  vocabulary, dashboards.
- Shipped products: howe2math.com (SaaS), tappymaps.com (interactive maps),
  data-driven eBay ops. Full-stack + spatial tooling proof.
- Active LLM / generative-AI practice (tooling, agents, applied workflows) —
  justifies the `ai_software` discovery lane alongside GIS.
- Nearly 8 years hotel operations management, Jan 2015 – Aug 2022 (P&L, teams, stakeholders).
- FEMA ICS certifications ×10; emergency-management background (Red Cross
  disaster planning).

## Reference taxonomy (GEO CAREERS weekly newsletter categories)

The GEO CAREERS newsletter Max receives weekly organizes the market as:
GIS & Geospatial Analysis · Geospatial Software & Data Engineering · Civil &
Transportation Engineering/Planning · Environmental, Water & Natural/Cultural
Resources · Lidar, Photogrammetry & Remote Sensing · Product/Project & Customer
Solutions (Geo/EO) · Surveying & Geomatics · Defense & Intelligence.
Our categories map onto these.

## Employers seen in the real search (registry candidates)

Sprint/interview history: Geosyntec, TRC Companies, Cambridge Systematics,
CTPS, MAPC, HMMH, BSC Group, Regrid, MAK Technologies, OpenGov, CivilGrid,
MITRE, MIT Lincoln Laboratory, Finley Engineering, micro1, Tetra Tech,
Westinghouse (alert), SAI Group. Newsletter regulars: Woolpert, Esri, Planet,
Muon Space, MapLibre (remote contract!), Oak Ridge National Laboratory.

## Aggregators + local GIS boards (Indeed / LinkedIn / NeoGov)

These are where Boston municipal and consultancy ads actually appear — but
they are **discovery hints**, not sources of truth (PLAN.md):

| Surface | How we use it | Why not scrape the listing page |
|---|---|---|
| **Adzuna** | Official free search API → resolve to employer/ATS | Best NE municipal / consultancy coverage. Easiest Actions setup: put `app_id:app_key` in the existing `ADZUNA_APP_ID` secret (one value). |
| Indeed | **Apify scraper** only | Direct fetch returns **403**; no public search API |
| LinkedIn | **Apify scraper** only | JS / login wall; no public search API |
| governmentjobs.com (NeoGov) | Google `site:governmentjobs.com GIS MA`, then the job page's JobPosting data | No public JSON API; hosts most MA town/city GIS roles |
| **Raven's Roles** | Key-free `GET /api/jobs` → apply URLs + lat/lng | Curated GIS/env/NR NeoGov dump |
| GISjobs.com / GJC / Earthworks | Google `site:` queries | Fragile HTML, no stable API |
| Conservation Job Board | Key-free HTML parse of NE state + GIS pages | Plain HTTP |

Every hit is still resolved toward a Greenhouse/Lever/Ashby/employer URL when
one exists; aggregator-only rows keep a lower trust score.

## What "international remote" means here

Remote-first geospatial employers exist across Europe/Canada/elsewhere (ICEYE
is Finnish; MapLibre hires location-unspecified contract). Surface those roles
when they are workable from the US East Coast; flag employer country on the
globe so Max can judge eligibility/timezone himself. Never surface
international on-site roles.
