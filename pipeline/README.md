# gisjobs pipeline — personal New England + remote hunt

Discovers GIS / GIS-adjacent jobs, keeps **New England on-site** or **remote
anywhere**, trust-scores + worth-scores them, and builds a 7-day apply queue.

Writes:

- `../web/public/data/jobs.json`
- `../web/public/data/meta.json`
- `../web/public/data/queue.json`

Application status persists in `data/applications.json` (gitignored cache).

## Setup

```bash
cd pipeline
uv sync
cp .env.example .env   # optional keys: USAJOBS, Google search, Adzuna, JSearch
```

## Daily loop (next 7 days)

```bash
uv run gisjobs refresh --limit 200   # scrape + enrich + scope filter
uv run gisjobs sprint --days 7 --per-day 5
uv run gisjobs status

# after each application
uv run gisjobs mark <job-id> applied
```

Fixtures (no API keys):

```bash
uv run python scripts/make_fixtures.py
```

## Test

```bash
uv run pytest
```

## Modules

| Module | Role |
|---|---|
| `discover` | Employer boards (**no key**) + USAJOBS + Google site: sweep |
| `atsboards` | Cached, key-free board fetching: Greenhouse/Lever/Ashby/BambooHR/Workday/Jibe/iCIMS/Jobvite/HTML pages |
| `classify` | Is it geospatial? Which `Category`? (pure logic) |
| `resolve` | ATS detect, canonical URL, dedupe |
| `extract` | ATS JSON APIs / the page's own JobPosting data (`jsonld`) |
| `geocode` | Location → state / lat / lng / remote |
| `score` | Trust 0–100 + reasons |
| `worth` | Apply-priority score for this personal hunt |
| `scope` | Keep New England **or** remote |
| `apply` | Sprint planner + applications.json |
| `export` / `pipeline` | Orchestration + CLI |
