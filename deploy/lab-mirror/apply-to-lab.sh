#!/usr/bin/env bash
# Apply the GIS Jobs Atlas mirror to mapzimus/lab and open a PR.
# Needs write access to mapzimus/lab via gh auth, or:
#   LAB_REPO_TOKEN / GH_TOKEN = PAT with Contents + Pull requests write
#   bash deploy/lab-mirror/apply-to-lab.sh
set -euo pipefail
ROOT="$(cd "$(dirname "$0")" && pwd)"
WORK="${TMPDIR:-/tmp}/mapzimus-lab-gis-jobs-$$"
BRANCH="cursor/gis-jobs-on-mapzimus-922b"

# Prefer an explicit lab token (Actions / Cursor secret) over ambient auth.
if [[ -n "${LAB_REPO_TOKEN:-}" ]]; then
  export GH_TOKEN="$LAB_REPO_TOKEN"
fi
if [[ -z "${GH_TOKEN:-}" && -z "${GITHUB_TOKEN:-}" ]]; then
  echo "No GH_TOKEN / LAB_REPO_TOKEN — relying on existing gh auth."
fi

cleanup() { rm -rf "$WORK"; }
trap cleanup EXIT

echo "Cloning mapzimus/lab..."
gh repo clone mapzimus/lab "$WORK" -- --depth 1
cd "$WORK"
git checkout -B "$BRANCH"

# Ensure push uses the token (gh clone may have used a read-only remote).
TOKEN="${LAB_REPO_TOKEN:-${GH_TOKEN:-${GITHUB_TOKEN:-}}}"
if [[ -n "$TOKEN" ]]; then
  git remote set-url origin "https://x-access-token:${TOKEN}@github.com/mapzimus/lab.git"
fi

echo "Installing vendor app..."
rm -rf vendor/apps/gis-jobs
mkdir -p vendor/apps/gis-jobs
cp -a "$ROOT/vendor-apps-gis-jobs/." vendor/apps/gis-jobs/

# Patch build.mjs routes if missing
python3 - <<'PY'
from pathlib import Path
p = Path("scripts/build.mjs")
t = p.read_text()
if '"gis-jobs": "/gis-jobs/"' not in t:
    t = t.replace(
        '  "smartpicker": "/smartpicker/",\n};',
        '  "smartpicker": "/smartpicker/",\n  "gis-jobs": "/gis-jobs/",\n};',
        1,
    )
if '"gis-jobs": "gis-jobs"' not in t and "gis-jobs: \"gis-jobs\"" not in t:
    t = t.replace(
        '  smartpicker: "smartpicker",\n};',
        '  smartpicker: "smartpicker",\n  "gis-jobs": "gis-jobs",\n};',
        1,
    )
p.write_text(t)
print("build.mjs ok")
PY

python3 - <<'PY'
import json
from pathlib import Path
p = Path("src/data/projects.json")
projects = json.loads(p.read_text())
entry = {
  "slug": "gis-jobs",
  "title": "GIS Jobs Atlas",
  "description": "Personal New England + remote GIS job map — daily refresh from public boards and APIs, trust/worth scoring, and an apply queue on an interactive map.",
  "category": "maps",
  "tags": ["MapLibre", "GIS", "jobs", "New England", "Atlas"],
  "url": "https://mapzimus.com/gis-jobs/",
  "status": "live",
  "updated": "2026-08",
}
if any(x.get("slug") == "gis-jobs" for x in projects):
    projects = [entry if x.get("slug") == "gis-jobs" else x for x in projects]
else:
    idx = next((i for i, x in enumerate(projects) if x.get("slug") == "boston-in-motion"), len(projects) - 1)
    projects.insert(idx + 1, entry)
p.write_text(json.dumps(projects, indent=2) + "\n")
print("projects.json ok")
PY

python3 - <<'PY'
from pathlib import Path
p = Path("vendor/SOURCES.md")
t = p.read_text()
row = "| `/gis-jobs/` | `mapzimus/gis-jobs-map` (`web/` static export) | Live job JSON preferred from upstream `web/public/data/`; snapshot baked in for offline fallback. |\n"
if "/gis-jobs/" not in t:
    needle = "\nDocumentation, source-only"
    t = t.replace(needle, "\n" + row + needle) if needle in t else (t.rstrip() + "\n" + row)
    p.write_text(t)
print("SOURCES.md ok")
PY

echo "Validating lab build..."
npm run check

git add vendor/apps/gis-jobs vendor/SOURCES.md scripts/build.mjs src/data/projects.json
git commit -m "$(cat <<'MSG'
Host GIS Jobs Atlas at mapzimus.com/gis-jobs

Mirror the mapzimus/gis-jobs-map Next static export under vendor/apps/gis-jobs
with basePath=/gis-jobs. Catalog card on the Maps shelf. Runtime prefers live
job JSON from the upstream repo so daily Actions refreshes show up without
re-vendoring the app shell.
MSG
)" || echo "Nothing new to commit"

git push -u origin "$BRANCH"
# Open PR if missing
if ! gh pr list --head "$BRANCH" --json number --jq '.[0].number' | grep -q '[0-9]'; then
  gh pr create --base main --head "$BRANCH" \
    --title "Host GIS Jobs Atlas at mapzimus.com/gis-jobs" \
    --body "$(cat <<'BODY'
## Summary
Hosts the personal GIS Jobs Atlas at **https://mapzimus.com/gis-jobs/** via the standard lab vendor mirror.

- `vendor/apps/gis-jobs/` — Next static export (`basePath=/gis-jobs`)
- Catalog card on the **Maps** shelf
- Runtime prefers live `jobs.json` from `mapzimus/gis-jobs-map` (daily Actions refresh); vendored `data/` is fallback

## After merge
Cloudflare Pages deploys automatically. Open https://mapzimus.com/gis-jobs/
BODY
)"
else
  echo "PR already exists"
  gh pr view --head "$BRANCH" --web || gh pr list --head "$BRANCH"
fi

echo "Done."
