# Free / freemium job APIs

Optional discovery sources wired in `pipeline/src/gisjobs/freeapis.py`.
Missing credentials skip that vendor; **The Muse always runs** (no key).

Also raised `REMOTE_ELSEWHERE_CAP` from 25 → 100 so remote volume from these
feeds is not discarded after discovery.

## Add these GitHub Actions secrets

Repo → **Settings → Secrets and variables → Actions → Repository secrets**.

| Secret | Signup | Why |
|---|---|---|
| `JSEARCH_API_KEY` | [RapidAPI JSearch](https://rapidapi.com/letscrape-6bRBa3QguO5/api/jsearch) | Closest free “Google for Jobs” aggregate |
| `JOOBLE_API_KEY` | [Jooble API](https://jooble.org/api/about) | Multi-board aggregator |
| `FINDWORK_API_KEY` | [Findwork developers](https://findwork.dev/developers/) | Remote/tech; 500 req/mo free |
| `CAREERONESTOP_USER_ID` + `CAREERONESTOP_API_KEY` | [CareerOneStop Web API](https://www.careeronestop.org/Developers/WebAPI/home.aspx) | USDOL / state job banks |
| *(none)* | [The Muse API](https://www.themuse.com/developers/api/v2) | Always on |

Still the strongest NE municipal source: `ADZUNA_APP_ID` as `id:key` (or + `ADZUNA_APP_KEY`).

Local: copy `pipeline/.env.example` → `pipeline/.env` and fill the same names.

After adding secrets: **Actions → Refresh jobs data → Run workflow**.

## International remote

- **JSearch** — fans out `country=gb|ca|de|nl|au|…` with `remote_jobs_only`
- **Adzuna** — same country codes with remote-keyword queries (on-site abroad dropped)
- **Jooble** — Remote / Europe / UK / Canada / Germany / Netherlands / Australia locations
- **Remotive** — also `postgis`, `mapbox`, `geoint`, `lidar`, `qgis`, etc.

LinkedIn has **no free API**. Firecrawl `site:linkedin.com/jobs … remote` (needs
`FIRECRAWL_API_KEY`) or pick LinkedIn up indirectly via JSearch / Google Jobs.

## What we skipped (and why)

| Source | Reason |
|---|---|
| Indeed / LinkedIn official APIs | Partner-only / paid; we use Firecrawl `site:` + JSearch |
| Google Custom Search JSON | Paid after free quota; JSearch covers Jobs better |
| ZipRecruiter / Glassdoor | No worthwhile free public API |

## Gmail job-alert emails

Separate path — see [gmail-job-feeds.md](./gmail-job-feeds.md).
