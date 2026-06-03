# gisjobs pipeline

Python (managed by [uv](https://docs.astral.sh/uv/)). Discovers U.S. geospatial
jobs, resolves them to canonical employer/ATS sources, geocodes, and
trust-scores them, then writes `../web/public/data/jobs.json`.

## Setup

```bash
cd pipeline
uv sync                  # install deps from pyproject.toml into .venv
cp .env.example .env      # then fill in your API keys
```

## Run

```bash
uv run gisjobs refresh --limit 50    # start small to control Firecrawl credits
```

## Test

```bash
uv run pytest
```

## Build order

TDD the pure-logic modules first:

`models` → `config` → **`score` (+tests)** → **`geocode` (+tests)** →
`resolve` (+dedupe tests) → `discover` → `extract` → `export` → `pipeline`.

Each module has a docstring pointing back to the relevant section of
[`../PLAN.md`](../PLAN.md). A starter (failing) test for the scorer is already in
`tests/test_score.py` — that's the recommended place to begin.
