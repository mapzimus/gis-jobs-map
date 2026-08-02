# GIS Jobs Atlas — web client

Personal New England + remote apply UI. Reads `public/data/jobs.json`,
`meta.json`, and `queue.json` from the pipeline.

```bash
npm install
npm run dev
```

Views:

- **Sprint** — 7-day apply board (primary)
- **By State** — New England choropleth
- **Map** — pin map for geocoded roles

Apply / skip / reject marks persist in browser `localStorage` and can also be
driven from the CLI (`gisjobs mark`).
