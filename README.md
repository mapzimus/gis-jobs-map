# GIS Jobs Atlas 🗺️

Scrapes the web for U.S. geospatial jobs, traces each posting back to its **real source** on the employer's own site/ATS, scores it for trustworthiness, and shows it all on a **big interactive USA map**.

Built for one GIS job hunt — designed to grow into a public tool for others.

## Status: pipeline core + web app built; live scrapers remain

The pure-logic pipeline core is implemented and tested (`uv run pytest` — 42 tests):
trust scoring with red-flag phrase detection (`score.py`), location normalization +
Census geocoder (`geocode.py`), ATS detection / URL canonicalization / fuzzy dedupe
(`resolve.py`), contract export (`export.py`), and the CLI wiring (`pipeline.py`).

The **web app** (Phase C) is also built: choropleth + clustered pin map, filters,
and a job-detail panel that explains every trust score. It ships with fixture data
(`pipeline/scripts/make_fixtures.py`) so it runs end-to-end today:
`cd web && npm install && npm run dev`.

Still to build: the two network stages — `discover.py` (Firecrawl + USAJOBS, needs
API keys) and `extract.py`. The full design and step-by-step build instructions
live in **[PLAN.md](PLAN.md)**.

## Two halves, one contract

- **`pipeline/`** — Python (managed by [uv](https://docs.astral.sh/uv/)). Discovers jobs, resolves them to canonical employer/ATS sources, extracts structured fields, geocodes to state + lat/lng, and computes a transparent trust score. Produces `web/public/data/jobs.json`.
- **`web/`** — Next.js + MapLibre + react-simple-maps. Reads `jobs.json` and renders the choropleth + pin map with filters. *(Created on brontosaurus — see PLAN.md, Phase C.)*

The **[data contract](docs/data-contract.md)** (`Job` record) is the only interface between the two halves — neither needs to know how the other works.

## Build it (on brontosaurus)

```bash
git clone https://github.com/mapzimus/gis-jobs-map.git
cd gis-jobs-map
# then follow PLAN.md — Phase B (pipeline), then Phase C (web app)
```

**Prereqs:** `uv`, `node`/`npm`, `git`, `gh`, and API keys (Firecrawl, USAJOBS, Anthropic) — see `pipeline/.env.example`.

## Why "canonical source"?

A job you can trace to the employer's own careers page or a real ATS (Greenhouse, Lever, Ashby, Workday…) is almost never a scam. So tracing every posting back to its source is simultaneously the **dedup** strategy, the **quality** filter, and the **primary anti-scam** signal. One idea, three wins.
