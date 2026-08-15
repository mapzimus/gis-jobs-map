# Publish GIS Jobs Atlas to mapzimus.com

This folder is a ready-to-apply mirror for [`mapzimus/lab`](https://github.com/mapzimus/lab).

## One command (needs write access to `mapzimus/lab`)

From this repo:

```sh
bash deploy/lab-mirror/apply-to-lab.sh
```

That clones lab, copies `vendor/apps/gis-jobs/`, registers `/gis-jobs/`, runs `npm run check`, pushes a branch, and opens the PR.

After merge, Cloudflare Pages serves **https://mapzimus.com/gis-jobs/**.

Job data stays fresh automatically: the client loads JSON from
`raw.githubusercontent.com/mapzimus/gis-jobs-map/main/web/public/data/`
after each Actions refresh. Re-run this script only when the **web app UI** changes.
