# Handover — continuing GIS Jobs Atlas locally

> **Update 2026-09-19 — direct sources or nothing.** Firecrawl is gone. Every
> row now comes from an employer's own board, a .gov page, or a page whose
> schema.org `JobPosting` block was read directly (`jsonld.py`). Aggregator
> apply links (Jooble & co.) are never canonical any more: such rows show as
> unverified and mostly fall below the queue floor until a direct source is
> found — expect the queue to shrink to real postings on the first refresh
> after this lands, then grow as the registry fills. New in the registry, all
> verified live: Geosyntec (iCIMS), TRC Companies and Bowman (Jibe JSON),
> Cambridge Systematics (Jobvite), Draper (Workday), Woodard & Curran (Lever),
> Chloris Geospatial (BambooHR), City of Worcester and LandTech (HTML lists).
> MITRE's Workday tenant was dead and was removed (their site is Phenom now).
> Free keys worth setting: `USAJOBS_API_KEY` + `USAJOBS_EMAIL`, and
> `GOOGLE_CSE_KEY` + `GOOGLE_CSE_CX` for the NeoGov/GIS-board `site:` sweep
> and for tracing Jooble rows to the employer's page (`directsource.py`).
> Still search-only (no key-free list API): MIT Lincoln Lab, ORNL,
> Westinghouse (SuccessFactors), Tetra Tech (Taleo), Finley and GES (ADP),
> MAPC (NeoGov). Bot-blocked from a sandbox, untested from Actions: National
> Grid, Wood, CRCOG, Sanborn. The rest of this file predates that change.

Written at the end of the cloud session that shipped PRs #3–#6. Everything
below was verified, not assumed; where something is unverified it says so.

---

## Where the project actually is

**Live:** https://mapzimus.github.io/gis-jobs-map/ — deploy run #3 succeeded,
site returns HTTP 200 and serves the real data.

| | State |
|---|---|
| Pipeline tests | 163 passing, no network I/O |
| Exported jobs | 9, **100% with a canonical URL**, all 9 verified HTTP 200 |
| Job locations | all 9 remote — `byState` is `{}`, `newEnglandCount` is 0 |
| ATS registry | 19 employer boards, every slug verified live |
| Discovery keys | none configured yet — ATS boards only |

**Discovery funnel as measured:** 1127 postings across 19 boards → ~190
genuinely geospatial → 9 surviving the New England + remote scope filter.

### ⚠️ The Pages site is publicly readable

The repo is private, but the Pages site was reachable **unauthenticated** —
`jobs.json` and `meta.json` both fetched fine from outside. That exposes your
queue and sprint plan (job postings, no credentials). On Pro this is
changeable: *Settings → Pages → Visibility → Private*. Decide deliberately.

---

## What this session changed

1. **Key-free ATS discovery** (PR #3). `discover()` used to return `[]` without
   an API key, so the repo only ever held synthetic fixtures — the pipeline had
   never run for real. Greenhouse/Lever/Ashby publish unauthenticated board
   JSON, so a curated registry (`config.ATS_BOARDS`) yields real canonical jobs
   with zero secrets. Every job found this way is verified by construction.
2. **Four latent bugs** fixed in the same PR: `Job.category` was never assigned
   (dead UI filter + a worth-score penalty on every job); `_parse_location`
   dropped the remote flag (killing every remote Greenhouse/Lever job at the
   scope filter); Esri's custom career URLs broke extraction for all 17 of its
   candidates; Ashby's location field had been renamed.
3. **HTML in descriptions** (PR #4) — `_strip_html` ran in the wrong order.
4. **GitHub Pages hosting** (PR #4/#5/#6) — static export, subpath-safe fetches,
   auto-deploy chained off the daily refresh.
5. **Map resilience + framing** (PR #5).

---

## Landmines already hit — don't rediscover these

**`gis` is a substring of "lo*gis*tics" and "strate*gis*t".** A naive
`"gis" in title.lower()` filter pulls in supply-chain and marketing roles. All
short keywords in `classify.py` use `\b` boundaries. Tests pin this.

**Company boilerplate defeats description-based relevance.** Every posting at a
SAR-satellite company repeats "operates the world's largest SAR constellation",
which clears any description threshold — ICEYE's *Chief of Staff* and *IT Site
Engineer* both scored as geospatial. Board enumeration therefore requires the
signal in the **title** (`is_geospatial(..., strict=True)`).

**Greenhouse `absolute_url` may point at a custom career site.** Esri publishes
`esri.com/careers/{id}?gh_jid={id}` — no board slug, and the last path segment
parses as `{id}?gh_jid={id}`. Candidates carry `ats_slug`/`ats_posting_id`
recorded at discovery; trust those over URL parsing.

**Greenhouse returns `content` HTML-*escaped*.** Unescape *before* stripping
tags — stripping first finds nothing and the later unescape manufactures the
tags back.

**A blocked basemap CDN hangs, it doesn't error.** MapLibre fires no `error`
event, so the map sat blank forever. `MapView` falls back to a local style on
an 8s deadline. A symbol layer needs a `glyphs` endpoint, which the offline
style lacks — hence the conditional around `cluster-count`.

**The map container is ~776px, not full width.** At zoom 3.4 that's ~52° of
longitude, so the old static default view ended at -72.7° and *every New
England pin was off-screen*. It now fits bounds to located jobs, once.

**`GITHUB_TOKEN` cannot enable Pages.** `configure-pages` with
`enablement: true` fails with `Resource not accessible by integration`.
Enabling Pages is a permanent manual step (already done).

**Pushes made with `GITHUB_TOKEN` do not trigger other workflows.** The daily
refresh commits data, so the Pages deploy also triggers on `workflow_run` after
"Refresh jobs data" — without that the site would silently serve stale data.

---

## Local setup

```bash
git clone https://github.com/mapzimus/gis-jobs-map.git
cd gis-jobs-map

# Pipeline — works with no keys at all
cd pipeline
uv sync
uv run pytest -q                     # expect 163 passed
uv run gisjobs refresh --limit 200
uv run gisjobs sprint --days 7 --per-day 5
uv run gisjobs status

# Web
cd ../web
npm install
npm run dev                          # http://localhost:3000, no basePath needed
```

Optional keys widen discovery past the board registry. `.env` is gitignored:

```bash
cd pipeline && cp .env.example .env   # USAJOBS_API_KEY, GOOGLE_CSE_KEY, GOOGLE_CSE_CX
```

For CI, the same values go in **repo Settings → Secrets and variables →
Actions**. `USAJOBS_EMAIL` must be the registered address — USAJOBS sends it as
the `User-Agent` header and rejects requests without it.

To reproduce a Pages build exactly:

```bash
cd web && NEXT_PUBLIC_BASE_PATH=/gis-jobs-map npm run build   # -> web/out
```

---

## What to do next, in priority order

### 1. Add the API keys and re-run discovery
The single highest-value step. Current yield is 9 jobs, all remote, **zero in
New England** — a structural consequence of the ATS-only surface, not a bug.
USAJOBS is the most promising untapped source for actual *on-site New England*
roles: clean API, no scraping, and series 0150/1370/1372/1373 map directly onto
geospatial work. `discover.py` already implements it; it just needs the key.

After adding keys, re-check the funnel and see whether `newEnglandCount` moves
off zero. If it does, the Map view gets its first real pins.

### 2. Reach the ATS platforms New England actually uses
Most NE engineering, environmental and municipal employers are on **Workday,
iCIMS, or NeoGov**, none of which have an equivalent public board API — so they
are invisible to the current discovery. This is the real ceiling on New England
coverage. Options, roughly in order of effort: per-tenant Workday JSON
endpoints (`/wday/cxs/{tenant}/{site}/jobs`, POST, undocumented but stable);
NeoGov for municipal/state roles; the page's own JobPosting block (`jsonld.py`)
is the general extraction fallback (free).

### 3. Widen the ATS registry
Adding an employer is cheap. Verify the slug is live, then append to
`config.ATS_BOARDS`:

```bash
curl -s "https://boards-api.greenhouse.io/v1/boards/<slug>/jobs" | head -c 300
curl -s "https://api.lever.co/v0/postings/<slug>?mode=json" | head -c 300
curl -s "https://api.ashbyhq.com/posting-api/job-board/<slug>" | head -c 300
```

Only add employers that actually post geospatial roles — each entry costs an
HTTP round trip per refresh. Woodard & Curran, for instance, is on Lever with
67 jobs but **zero** geospatial titles, so it was deliberately left out.

### 4. Tune the trust/worth scoring against real data
Both scorers were written against fixtures and have now seen exactly 9 real
jobs, all scoring 83–86 trust. That range is too narrow to be discriminating.
Worth revisiting once the corpus is larger.

### 5. Decide on Pages visibility
See the warning at the top.

---

## Prompt to start the local session

> I'm continuing work on the GIS Jobs Atlas (`~/gis-jobs-map`), a personal
> GIS/geospatial job-search client for a New England + remote hunt. It's live at
> https://mapzimus.github.io/gis-jobs-map/ and auto-deploys from `main`.
>
> Read `docs/HANDOVER.md` first — it has verified current state, the landmines
> already hit, and prioritized next steps. `PLAN.md` is the long-term design;
> `docs/data-contract.md` is the `Job` record shared between the Python pipeline
> and the Next.js app.
>
> Confirm the baseline before changing anything: `cd pipeline && uv sync &&
> uv run pytest -q` should report 163 passing.
>
> The current corpus is 9 jobs, all remote, none in New England. My goal is to
> surface real **on-site New England** roles. Start with item 1 in the handover's
> next-steps list (wire up the USAJOBS + Google search keys and re-run discovery),
> then report what the funnel looks like before moving on.
>
> Notes: `.env` and `pipeline/data/` are gitignored — never commit keys. Match
> the existing style: pure logic separated from network calls, tests that don't
> touch the network, and comments explaining *why* rather than *what*.
