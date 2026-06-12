# GIS Jobs Atlas — web app

Next.js (App Router) + TypeScript + Tailwind. Reads the data contract the
pipeline writes (`public/data/jobs.json` + `meta.json`) and renders:

- **By State** — SVG choropleth (d3-geo Albers USA + us-atlas TopoJSON),
  states shaded by job count; click a state to filter.
- **Map** — MapLibre pin map with built-in clustering; pins colored by trust
  score (red < 40 ≤ amber < 70 ≤ green); remote jobs surface in a corner chip
  and the list instead of fake coordinates.
- Filters (trust slider, category, remote, salary, state), a sortable job
  list, and a detail panel that links to the **canonical posting** and itemizes
  every trust-score reason.

## Run

```bash
npm install
npm run dev      # http://localhost:3000
```

The repo ships with fixture data so the app works before the pipeline's
network stages are live. Regenerate fixtures with
`cd ../pipeline && uv run python scripts/make_fixtures.py`, or replace them
with real data via `uv run gisjobs refresh`.

## Notes

- Basemap: Carto Positron style (token-free). Swap `STYLE_URL` in
  `components/MapView.tsx` to change it.
- `public/data/states-10m.json` is unprojected us-atlas TopoJSON; the
  choropleth projects it with `geoAlbersUsa` at render time.
- Keep `lib/types.ts` in sync with `pipeline/src/gisjobs/models.py` — see
  `docs/data-contract.md`.
