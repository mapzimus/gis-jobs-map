# GIS Jobs Atlas — Personal Search Client

Personal GIS / GIS-adjacent job search client for a **New England + remote**
hunt. Scrapes once a day, traces postings back to real employer/ATS sources,
scores trust + apply-worth, and drives a **7-day apply sprint**.

Built to get *you* a job first. The public USA-map atlas is a later phase —
using your own tool in the hunt is the product story.

## What it does

1. **Discover** GIS + adjacent roles from public ATS boards (**no API key**),
   plus USAJOBS and Firecrawl web search when keys are configured
2. **Resolve** each hit to a canonical Greenhouse / Lever / Ashby / Workday / USAJOBS URL
3. **Filter** to New England on-site/hybrid **or** remote anywhere (including international)
4. **Score** trust (is it real?) and worth (should I apply this week?)
5. **Sprint** — queue the top worthwhile jobs across 7 days and track applied / skipped

## Discovery without API keys

Greenhouse, Lever and Ashby publish every posting on a company's board as
**unauthenticated JSON**. The pipeline enumerates a curated registry of
geospatial employers' boards (`config.ATS_BOARDS`), so `gisjobs refresh`
returns real, canonical jobs on a fresh clone with nothing configured — and
the daily GitHub Actions refresh needs no secrets.

This inverts the usual flow: instead of searching the open web and tracing
hits *back* to a canonical source, it starts **at** the source, so every job
found this way is verified by construction (100% `canonicalUrl` coverage,
trust ≥ 80).

The tradeoff is **coverage, not quality** — you only see employers in the
registry. Two limits worth knowing:

- Most New England engineering, environmental and municipal employers use
  Workday, iCIMS or NeoGov, which have no equivalent public API. They are not
  reachable this way, which is why in-scope yield skews remote.
- A big geospatial employer is not automatically a New England one. Esri
  posts ~170 geospatial roles, but its offices are Redlands, Charlotte,
  St. Louis and Denver — nearly all fall outside a New England + remote scope.

### Secrets that actually feed the live refresh

The daily **Actions → Refresh jobs data** job only reads **GitHub repository
Actions secrets** — not Cursor secrets, not Dependabot secrets, not a local
`pipeline/.env`.

For New England towns/consultancies you need **both**:

| Secret name | From Adzuna dashboard |
|---|---|
| `ADZUNA_APP_ID` | Application ID |
| `ADZUNA_APP_KEY` | API Key (`app_key`) |

If you only set the ID, Adzuna is skipped (that is the current failure mode).
`ADZUNA_API_KEY` is accepted as an alias for the key. After saving, re-run
**Refresh jobs data** and check the “Check discovery secrets” step — both
must say `set`.

Set `FIRECRAWL_API_KEY` / `USAJOBS_API_KEY` to widen past the registry. To add
an employer, verify the slug is live and append it to `ATS_BOARDS`:

```bash
curl -s "https://boards-api.greenhouse.io/v1/boards/<slug>/jobs" | head -c 300
```

## Quick start

```bash
# Pipeline — works with no .env at all
cd pipeline
uv sync
uv run gisjobs refresh --limit 200

# Optional: widen discovery beyond the ATS board registry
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

To work offline against synthetic data instead of live boards:

```bash
cd pipeline && uv run python scripts/make_fixtures.py
```

## Daily refresh

`.github/workflows/refresh.yml` runs every day at 07:00 UTC (or on demand).
It writes `web/public/data/{jobs,meta,queue}.json`.

## Hosting (GitHub Pages)

The app is a **fully static export** — no server, no API keys in the browser —
published to `https://<owner>.github.io/<repo>/` by
`.github/workflows/pages.yml`.

**One-time setup, required before any deploy can succeed:**

> repo *Settings → Pages → Build and deployment → Source:* **GitHub Actions**

This can't be automated. Creating a Pages site needs admin rights that
`GITHUB_TOKEN` doesn't have, so a workflow can deploy to Pages but can never
switch Pages on in the first place. Until it's set, the build fails at
`configure-pages` with `Get Pages site failed … Not Found`.

**Plan requirement:** Pages on a **private** repo needs GitHub Pro/Team/
Enterprise. On the Free plan the repo must be **public** — a GitHub billing
rule, not something the workflow can work around.

It deploys on every push to `main` that touches `web/`, on manual dispatch,
and after each daily refresh — that last trigger is deliberate: the refresh
commits with `GITHUB_TOKEN`, and pushes made with that token don't start other
workflows, so without a `workflow_run` trigger the site would keep serving
stale data.

Apply status (applied / skipped / rejected) is stored in **localStorage**, so
the hosted site stays usable and personal without a backend. It's per-browser
and separate from the CLI's `pipeline/data/applications.json`; `gisjobs mark`
remains the source of truth that feeds the committed `queue.json`.

Building locally the way Pages does:

```bash
cd web
NEXT_PUBLIC_BASE_PATH=/gis-jobs-map npm run build   # -> web/out
npx serve out    # or any static server
```

`npm run dev` needs no base path and still serves from `/`.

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
