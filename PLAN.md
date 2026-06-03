# GIS Jobs Atlas — Build Plan

> Working repo name: **`gis-jobs-map`** (rename freely — e.g. `geojobs-atlas`, `gis-job-atlas`).
> This plan is self-contained: it can be dropped into a fresh Claude Code session on **brontosaurus** and executed end-to-end.

---

## Context

Why this exists: the GIS/geospatial job hunt is painful — listings are scattered across niche boards, government portals, and big aggregators; the *same* job appears many times; and the space is polluted with scam/ghost ads. This project scrapes the web for U.S. geospatial jobs, **traces every posting back to its real source on the employer's own site/ATS**, scores each one for trustworthiness, and presents the result as a **big interactive USA map**. Built first for the author's own search, designed to grow into a public tool for others.

Built with the **superpowers** workflow (brainstorm → plan → execute). Requirements were locked via brainstorming; this is the design + implementation plan.

---

## Locked decisions (from brainstorming)

| Decision | Choice |
|---|---|
| **Scope** | Broad geospatial — GIS analyst/dev/tech, remote sensing, cartography, photogrammetry/LiDAR, surveying, spatial data science/eng, geospatial PM. **USA + remote**. |
| **Sources** | All surfaces (GIS boards, government, big boards) used only for **discovery**. The **canonical employer/ATS posting is the source of truth**; everything dedupes back to it. |
| **Stack** | **Python pipeline** (data) + **Next.js/React** web app (map UI). Decoupled via a `jobs.json` data contract. |
| **v1 audience** | Just the author; **refreshed on demand** (no servers/scheduler yet). Public + scheduled is a later phase. |
| **Trust model** | **Transparent**: show everything with a 0–100 trust score + plain-English reasons; filter with a slider. (Flip to "verified-first" later once tuned.) |
| **Execution** | On **brontosaurus** (lean session) using parallel agents + TDD. |

---

## Architecture

Two halves, one contract. Neither half knows how the other works — the **`jobs.json` file is the only interface**.

```
[ Python pipeline ]  --writes-->  web/public/data/jobs.json  --read by-->  [ Next.js map app ]
 discover→resolve→extract→geocode→score→export                              choropleth + pins + filters
```

### The data contract — one `Job` record

```ts
// web/lib/types.ts  (mirror in pipeline/src/gisjobs/models.py as a Pydantic v2 model)
type Job = {
  id: string;                 // stable hash of canonicalUrl (fallback: employer+title+state)
  title: string;
  employer: string;
  category: "gis" | "remote_sensing" | "cartography" | "surveying" | "spatial_ds" | "geo_dev" | "other";
  sourceUrl: string;          // where we DISCOVERED it
  canonicalUrl: string | null;// the REAL employer/ATS posting — the heart of the project
  sourceType: "employer" | "ats" | "board" | "gov" | "aggregator";
  atsVendor: string | null;   // greenhouse | lever | ashby | workday | icims | smartrecruiters | null
  city: string | null;
  state: string | null;       // 2-letter USPS; null when remote/unknown
  lat: number | null;
  lng: number | null;
  remote: boolean;
  salaryMin: number | null;
  salaryMax: number | null;
  postedDate: string | null;  // ISO 8601
  firstSeen: string;          // ISO — when OUR pipeline first saw it (ghost-job signal)
  description: string;        // trimmed
  trustScore: number;         // 0–100
  trustReasons: { code: string; label: string; polarity: "pos" | "neg"; weight: number }[];
};
```

Pipeline also writes `web/public/data/meta.json` (`lastRefresh`, totals, per-state counts) so the choropleth and stats bar don't recompute from scratch.

---

## Canonical-source strategy (the key idea)

**Don't scrape blindly — discover, then pull clean data from the source.**

1. **Discover** which employers/roles exist (Firecrawl search + USAJOBS API + optional Firecrawl `map` over GIS boards).
2. **Resolve to canonical source.** Detect the ATS from the URL and prefer its **public JSON API** — no scraping, no anti-bot:
   - **Greenhouse:** `https://boards-api.greenhouse.io/v1/boards/{company}/jobs?content=true`
   - **Lever:** `https://api.lever.co/v0/postings/{company}?mode=json`
   - **Ashby:** `https://api.ashbyhq.com/posting-api/job-board/{company}`
   - **Workday / iCIMS / SmartRecruiters:** per-tenant; fall back to Firecrawl `scrape`/`extract`.
   - **USAJOBS:** `https://data.usajobs.gov/api/search` (free key + `User-Agent` + `Authorization-Key` headers) — clean gov data, no scraping. Query by keyword (GIS, geospatial, remote sensing) and series (0150 Geography, 1370 Cartography, 1372 Geodesy, 1373 Land Surveying).
3. **Fall back to Firecrawl** `scrape`/`extract` (JSON format + schema) only when no clean API exists.
4. **Dedupe** to one record per real job: key = normalized `employer + title + state`; merge near-duplicates with `rapidfuzz`; keep the most-canonical source.

URL → ATS detection uses `tldextract` + regex on known patterns (`boards.greenhouse.io/<co>`, `jobs.lever.co/<co>`, `<co>.myworkdayjobs.com`, `jobs.ashbyhq.com/<co>`, `careers-<co>.icims.com`, `jobs.smartrecruiters.com/<co>`).

---

## Trust / scam scoring (transparent, 0–100 + reasons)

Layered defense — each layer adds reason codes so nothing is a black box. Start at neutral 50, clamp 0–100.

| Layer | Signal | Effect |
|---|---|---|
| **0 — Source (biggest)** | Resolved to employer/ATS canonical source | **+30** `verified_source` |
| | Government (USAJOBS) | **+25** `gov_source` |
| | Aggregator-only, no canonical found | **−20** `untraceable` |
| **1 — Domain** | Domain age via WHOIS/RDAP (older = safer) | up to **+10** `aged_domain` / **−20** `new_domain` (<90d) |
| | Contact uses free email (gmail/outlook/yahoo) | **−15** `free_email_contact` |
| **2 — Content** | Red-flag phrases: upfront fees, "buy equipment", pay-before-start, SSN/bank early, Telegram/WhatsApp-only, unrealistic pay | **−10 each** `redflag_*` |
| | Structured salary present, real description length, posted recently | small **+** `has_salary`, `detailed`, `recent` |
| **3 — Optional LLM pass** | Anthropic API classifies posting text → scam likelihood + rationale | adjusts score, adds `llm_flag` |

Portability note: **Malwarebytes ScamGuard** reputation checks (used here in Cowork) are *not* available as a runtime API on brontosaurus — the portable scorer relies on **WHOIS + heuristics + the Anthropic LLM pass**, which covers the same ground. (ScamGuard can be a manual spot-check booster.)

v1 default: **show all, sorted by trust** (it's a learning instrument). Once tuned, flip the default filter to hide `< X` behind a toggle.

---

## Repository structure

```
gis-jobs-map/
├── pipeline/                       # Python, managed by uv
│   ├── pyproject.toml
│   ├── .env.example                # FIRECRAWL_API_KEY, USAJOBS_API_KEY, USAJOBS_EMAIL, ANTHROPIC_API_KEY
│   ├── src/gisjobs/
│   │   ├── models.py               # Pydantic v2: Job, TrustReason, Candidate
│   │   ├── config.py               # settings + SOURCE REGISTRY (which boards/ATS/queries)
│   │   ├── discover.py             # Firecrawl search + USAJOBS API + Firecrawl map → Candidates
│   │   ├── resolve.py              # ATS detect, redirect-follow, ATS public APIs, dedupe
│   │   ├── extract.py              # Firecrawl extract/scrape (JSON+schema) for non-API sources
│   │   ├── geocode.py              # Census geocoder + location normalization → state/lat/lng
│   │   ├── score.py                # transparent trust scoring (pure logic — TDD this)
│   │   ├── pipeline.py             # orchestrates the run; CLI entrypoint `gisjobs`
│   │   └── export.py               # write web/public/data/jobs.json + meta.json
│   ├── tests/                      # pytest — focus on score.py, geocode.py, resolve.py dedupe
│   └── data/                       # raw/intermediate cache (gitignored)
├── web/                            # Next.js App Router + TS + Tailwind
│   ├── app/{layout.tsx,page.tsx}
│   ├── components/{MapView,StateChoropleth,FilterSidebar,JobList,JobDetail,StatsBar}.tsx
│   ├── lib/{types.ts,data.ts}
│   └── public/data/{jobs.json,meta.json}   # the contract (produced by pipeline)
├── .github/workflows/refresh.yml   # (Phase E) scheduled refresh
├── .gitignore   ├── README.md   └── PLAN.md
```

---

## Web app design

- **Stack:** Next.js (App Router) + TypeScript + Tailwind.
- **Map = two coordinated views toggled by a switch**, matching the two things you asked for:
  - **"By State" (choropleth):** `react-simple-maps` + `us-atlas` TopoJSON, **Albers-USA** projection (tucks AK/HI in neatly), states filled by job count from `meta.json`. This is the "giant USA map of jobs per state."
  - **"Map" (pins):** `maplibre-gl` + `react-map-gl` (token-free tiles) with **supercluster** clustering for individual job points; remote/"anywhere" jobs shown in a side bucket, not on the map.
- **Components:** `FilterSidebar` (category, remote toggle, **trust-score slider**, salary, state) → filters a shared job list; `JobList` (sortable by trust/date); `JobDetail` (title, employer, **link to `canonicalUrl`**, trust badges from `trustReasons`); `StatsBar` (total jobs, % verified-source, avg trust, last refresh).
- **Data loading:** fetch `public/data/jobs.json` client-side; filter in memory (fine for hundreds–few thousand). Color pins/rows by `trustScore`.

---

## Build phases (run on brontosaurus)

**Phase A — Scaffold & repo**
1. `mkdir gis-jobs-map && cd gis-jobs-map && git init`
2. Confirm GitHub auth: `gh auth status` (this Cowork machine is `mapzimus`; brontosaurus may need `gh auth login`).
3. Add `README.md`, copy this file to `PLAN.md`, add `.gitignore` (Python + Node + `.env` + `pipeline/data/`).
4. `gh repo create gis-jobs-map --private --source . --remote origin --push`

**Phase B — Pipeline (Python via uv)** — *use TDD for `score.py`, `geocode.py`, dedupe*
5. `cd pipeline && uv init && uv add firecrawl-py pydantic httpx tldextract rapidfuzz python-whois python-dotenv anthropic && uv add --dev pytest`
6. Fill `.env` from `.env.example` (keys below).
7. Implement in order: `models.py` → `config.py` (source registry) → `score.py` (+tests) → `geocode.py` (+tests) → `resolve.py` (+dedupe tests) → `discover.py` → `extract.py` → `export.py` → `pipeline.py` (CLI).
8. `uv run gisjobs refresh --limit 50` → produces `../web/public/data/jobs.json`. Start small to control Firecrawl credits, then widen.

**Phase C — Web app (Next.js)**
9. `cd ../web && npx create-next-app@latest . --ts --tailwind --app --eslint --src-dir=false`
10. `npm i maplibre-gl react-map-gl react-simple-maps d3-scale topojson-client supercluster us-atlas` (+ `@types/*` as needed)
11. Implement `lib/types.ts` → `lib/data.ts` → components → `app/page.tsx`.
12. `npm run dev` → map renders real jobs from `jobs.json`.

**Phase D — End-to-end verification** (see below).

**Phase E — Later: public + scheduled**
13. Deploy `web/` to **Vercel** (free); ships `jobs.json` with it.
14. **GitHub Actions** cron (`refresh.yml`): run pipeline → commit updated `jobs.json` → triggers Vercel redeploy.
15. Flip trust filter default to verified-first once tuned.

---

## Execution strategy (agents on brontosaurus)

Use superpowers: **`executing-plans`** + **`subagent-driven-development`**, **`test-driven-development`** for pure-logic modules.
Parallelizable units (independent → good agent fan-out):
- One agent per **pipeline module** (module + its tests).
- One agent per **web component**.
- One **research agent** to finalize the source registry (which GIS boards are live/scrapable, confirm USAJOBS series codes & rate limits, confirm ATS API shapes).
Sequential glue (do on main thread): `models.py`/`types.ts` first (the shared contract), then `pipeline.py` wiring, then web `page.tsx` assembly.

---

## Verification (prove it works end-to-end)

1. **Pipeline:** `uv run gisjobs refresh --limit 50` exits clean; `jobs.json` has ≥1 job per several states, each with `trustScore` + `trustReasons`.
2. **Canonical sourcing:** spot-check 5 jobs — high-trust ones link to a real Greenhouse/Lever/Workday/employer/USAJOBS posting; `sourceType`/`atsVendor` correct.
3. **Dedup:** seed two known duplicates (same job, two boards) → exactly one record survives.
4. **Scoring (tests):** `uv run pytest` — unit tests assert a planted scam (free email + new domain + "wire transfer") scores low with the right reason codes, and a verified ATS job scores high.
5. **Geocoding (tests):** "Boston, MA" → MA + plausible lat/lng; "Remote" → `remote:true`, `state:null`; "Greater Boston Area" → MA.
6. **Web — By State:** choropleth shades states by count; hover shows count.
7. **Web — Map:** pins render + cluster; clicking a pin opens `JobDetail` with a working `canonicalUrl` link and trust badges.
8. **Filters:** trust slider, remote toggle, and category filter all change the visible set + map.

---

## Prerequisites (gather before Phase B)

- **FIRECRAWL_API_KEY** — from firecrawl.dev dashboard (the running Cowork connector ≠ a programmatic key).
- **USAJOBS_API_KEY** + **USAJOBS_EMAIL** — register at developer.usajobs.gov (free; key emailed). Email goes in the `User-Agent` header, key in `Authorization-Key`.
- **ANTHROPIC_API_KEY** — for the optional LLM scam classifier / extraction fallback.
- **Census geocoder** — no key needed.
- Tools on brontosaurus: `python` + `uv`, `node`+`npm`, `git`, `gh` (this machine has all of these; verify on brontosaurus).

---

## Risks & things to verify during the build

- **Firecrawl credits:** scraping is metered — lean on the ATS/USAJOBS APIs, cap `--limit`, cache aggressively. Log what gets skipped (no silent truncation).
- **Anti-bot boards** (Indeed/LinkedIn/Google Jobs): treat as discovery hints only; prefer APIs. Respect each site's ToS.
- **Vague locations:** fall back to state centroids when precise geocoding fails.
- **WHOIS rate limits:** cache results; prefer RDAP.
- **Scam false positives:** exactly why v1 is "show all + score," not "auto-hide."
- **Portability of ScamGuard:** not available at runtime off-Cowork — rely on WHOIS + heuristics + LLM (already planned).
```