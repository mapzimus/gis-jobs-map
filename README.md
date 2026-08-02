# GIS Jobs Atlas — Personal Search Client

Personal GIS / GIS-adjacent job search client for a **New England + remote**
hunt. Scrapes once a day, traces postings back to real employer/ATS sources,
scores trust + apply-worth, and drives a **7-day apply sprint**.

Built to get *you* a job first. The public USA-map atlas is a later phase —
using your own tool in the hunt is the product story.

## What it does

1. **Discover** GIS + adjacent roles (USAJOBS + Firecrawl web search)
2. **Resolve** each hit to a canonical Greenhouse / Lever / Ashby / Workday / USAJOBS URL
3. **Filter** to New England on-site/hybrid **or** remote anywhere (including international)
4. **Score** trust (is it real?) and worth (should I apply this week?)
5. **Sprint** — queue the top worthwhile jobs across 7 days and track applied / skipped

## Quick start

```bash
# Pipeline
cd pipeline
uv sync
cp .env.example .env   # FIRECRAWL_API_KEY, USAJOBS_API_KEY, USAJOBS_EMAIL
uv run gisjobs refresh --limit 200
uv run gisjobs sprint --days 7 --per-day 5
uv run gisjobs status

# Mark applications as you go
uv run gisjobs mark <job-id> applied
uv run gisjobs mark <job-id> skipped --notes "too junior"

# Web UI
cd ../web
npm install
npm run dev
```

Open the **Sprint** view, work Day 1’s queue, open each canonical posting, mark applied.

Without API keys, generate local fixtures:

```bash
cd pipeline && uv run python scripts/make_fixtures.py
```

## Daily refresh

`.github/workflows/refresh.yml` runs every day at 07:00 UTC (or on demand).
It writes `web/public/data/{jobs,meta,queue}.json`.

## Repo layout

| Path | Role |
|---|---|
| `pipeline/` | Python (`uv`) — discover → resolve → extract → geocode → score → worth → sprint |
| `web/` | Next.js client — Sprint board + NE map + apply tracking |
| `docs/data-contract.md` | Shared `Job` record between halves |
| `PLAN.md` | Original public-atlas design (still the long-term north star) |

## CLI

```
gisjobs refresh [--limit N] [--no-scope]
gisjobs sprint  [--days 7] [--per-day 5]
gisjobs mark    <job-id> applied|queued|skipped|rejected [--notes "..."]
gisjobs status
```
