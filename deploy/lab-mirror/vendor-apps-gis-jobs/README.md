# GIS Jobs Atlas (static snapshot)

Upstream: https://github.com/mapzimus/gis-jobs-map (`web/` Next static export).

Built with `NEXT_PUBLIC_BASE_PATH=/gis-jobs`. At runtime the client prefers
live `jobs.json` / `meta.json` / `queue.json` from
`raw.githubusercontent.com/mapzimus/gis-jobs-map/main/web/public/data/`
and falls back to the `data/` snapshot in this folder.

Rebuild:

```sh
cd ../gis-jobs-map/web
NEXT_PUBLIC_BASE_PATH=/gis-jobs npm ci && NEXT_PUBLIC_BASE_PATH=/gis-jobs npm run build
rsync -a --delete out/ ../lab/vendor/apps/gis-jobs/ \
  --exclude README.md
```
