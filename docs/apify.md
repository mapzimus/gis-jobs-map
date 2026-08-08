# Apify — Indeed & LinkedIn scrapers

Connect Max’s Apify Indeed / LinkedIn Actors (or saved Tasks) to the atlas.

## Why

Indeed and LinkedIn have no free public search API. Firecrawl `site:` works
only while credits last. Apify Actors you already run are a better source:
structured JSON, apply URLs, and you control the schedule/budget in the Apify
console.

## Setup (recommended: Tasks + last-run)

1. In [Apify Console](https://console.apify.com/) open each scraper (Indeed,
   LinkedIn) → **Create task** with your GIS / Boston / remote queries.
2. Schedule the tasks daily (or run them manually once so a SUCCEEDED dataset
   exists).
3. Copy:
   - **API token** → Settings → Integrations
   - **Task ID** from each Task’s API panel (or the URL)
4. Add GitHub Actions **repository secrets**:

| Secret | Value |
|---|---|
| `APIFY_TOKEN` | Apify API token |
| `APIFY_INDEED_TASK` | Indeed task id (`username~task-name` or id) |
| `APIFY_LINKEDIN_TASK` | LinkedIn task id |

Optional:

| Secret / var | Default | Meaning |
|---|---|---|
| `APIFY_MODE` | `last` | `last` = read latest SUCCEEDED dataset (cheap). `run` = start a new scrape each refresh. |
| `APIFY_MAX_ITEMS` | `120` | Cap items pulled per platform |
| `APIFY_INDEED_ACTOR` / `APIFY_LINKEDIN_ACTOR` | — | Use Actor ids if you skip Tasks |
| `APIFY_ACTOR_INPUT_JSON` | — | Extra JSON merged into Actor input when `APIFY_MODE=run` |

Local: same names in `pipeline/.env`.

5. Merge the Apify PR → **Actions → Refresh jobs data**.
6. Confirm logs show Apify candidates and `gisjobs doctor` lists Apify Indeed /
   LinkedIn as configured.

## Modes

- **`last` (default)** — refresh does **not** start a new scrape. It reads the
  dataset from the latest SUCCEEDED Task/Actor run. Schedule scrapes in Apify;
  let GitHub Actions stay fast and cheap.
- **`run`** — Actions starts the Task/Actor, polls up to
  `APIFY_RUN_TIMEOUT_S` (default 600s), then reads items. Use for on-demand
  scrapes; watch Apify compute usage.

## What the pipeline does with results

- Normalizes common field names (`title` / `jobTitle`, `url` / `jobUrl`, …)
- Relevance-gates GIS / planning / related lanes
- Keeps New England on-site + remote; drops clear out-of-scope on-site
- Inline extract (`apify_indeed` / `apify_linkedin`) — no Firecrawl needed
- When Apify is enabled, Firecrawl skips `site:indeed.com` /
  `site:linkedin.com` queries (NeoGov `site:` still runs)

## Finding your Task / Actor id

- Task URL looks like `https://console.apify.com/actors/tasks/<id>/…`
- Actor slug looks like `username/actor-name` (we accept `/` or `~`)
- Or Task → **API** tab → copy the id used in `actor-tasks/{id}/runs`

Paste the Actor names you installed here if you want defaults hard-coded later.
