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

- **JSearch** — fans out `country=` across Europe (`gb|de|nl|fr|…`), Asia
  (`in|sg|jp|kr|hk|tw|ph|my|id|ae`), plus CA/AU/NZ, with `remote_jobs_only`
- **Adzuna** — EU/CA/AU/IN/SG country endpoints with remote-keyword queries
- **Jooble** — Remote / Europe / Asia / India / Singapore / Japan / Korea / …
- **Remotive** — also `postgis`, `mapbox`, `geoint`, `lidar`, `qgis`, etc.

**Requires `JSEARCH_API_KEY` in Actions** (or alias `RAPIDAPI_KEY`). Without it,
Europe/Asia volume barely moves — Jooble alone overlaps the existing corpus and
the old remote cap of 100 discarded leftovers.

LinkedIn / Indeed have **no free official API**. Preferred path: your Apify
scrapers — see [apify.md](./apify.md) (`APIFY_TOKEN` + task ids). Fallbacks:
the Google Programmable Search `site:` sweep (free, 100/day) or JSearch.

## Key-free niche boards (not secret-gated)

| Source | How | Notes |
|---|---|---|
| **[Raven's Roles](https://www.ravensroles.com/)** | `GET https://www.ravensroles.com/api/jobs` | ~1k GIS / env / natural-resources rows with apply links + coordinates. Always on; NE + remote gated in `ravensroles.py`. |
| Conservation Job Board | HTML parse of NE / GIS pages | See `nicheboards.py` |

## What we skipped (and why)

| Source | Reason |
|---|---|
| Indeed / LinkedIn official APIs | Partner-only / paid; Apify scrapers + JSearch instead |
| Firecrawl | Dropped 2026-09: metered, and the free path (ATS boards + page JobPosting data + Google Programmable Search) covers the same ground |
| ZipRecruiter / Glassdoor | No worthwhile free public API |

## Gmail job-alert emails

Separate path — see [gmail-job-feeds.md](./gmail-job-feeds.md).
