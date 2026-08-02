"""Pipeline orchestrator + CLI entrypoint (``gisjobs``).

Flow: discover -> resolve -> extract -> geocode -> score -> worth ->
scope filter -> dedupe -> merge apply state -> export.

Personal client commands::

    uv run gisjobs refresh --limit 200
    uv run gisjobs sprint --days 7 --per-day 5
    uv run gisjobs mark <job-id> applied
    uv run gisjobs status
"""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone

from dotenv import load_dotenv

from . import apply as apply_mod
from . import config
from .classify import classify
from .discover import discover
from .export import export
from .extract import extract
from .geocode import STATE_CENTROIDS, normalize_location
from .models import ApplyStatus, Job, make_job_id
from .resolve import dedupe_jobs, resolve
from .scope import filter_scope
from .score import detect_redflags, score_job
from .worth import score_worth


def refresh(
    limit: int = 50,
    jobs_path: str = config.JOBS_JSON,
    meta_path: str = config.META_JSON,
    queue_path: str = config.QUEUE_JSON,
    apps_path: str | None = None,
    scope: bool = True,
) -> list[Job]:
    """Run the full pipeline and write the data files. Returns the jobs."""
    print(f"[discover] up to {limit} candidates ...")
    candidates = discover(limit=limit, scope=scope)
    print(f"[resolve]  {len(candidates)} candidates -> canonical sources ...")
    candidates = resolve(candidates)

    print(f"[extract]  {len(candidates)} resolved candidates ...")
    jobs: list[Job] = []
    skipped = 0
    first_seen = datetime.now(timezone.utc).isoformat()
    for cand in candidates:
        partial = extract(cand)
        if partial is None:
            skipped += 1
            continue
        jobs.append(_enrich(partial, first_seen))
    if skipped:
        print(f"[extract]  skipped {skipped} candidates (extraction failed)")

    before = len(jobs)
    jobs = dedupe_jobs(jobs)
    if before != len(jobs):
        print(f"[dedupe]   {before} -> {len(jobs)} jobs")

    if scope:
        before = len(jobs)
        jobs = filter_scope(jobs)
        print(f"[scope]    New England + remote: {before} -> {len(jobs)} jobs")

    apps = apply_mod.load_applications(apps_path)
    jobs = apply_mod.merge_applications(jobs, apps)

    export(jobs, jobs_path, meta_path)
    apply_mod.export_queue(jobs, queue_path)
    verified = sum(1 for j in jobs if j.canonical_url)
    print(f"[export]   {len(jobs)} jobs ({verified} verified) -> {jobs_path}")
    return jobs


def build_sprint(
    *,
    days: int = config.SPRINT_DAYS,
    per_day: int = config.DEFAULT_APPS_PER_DAY,
    jobs_path: str = config.JOBS_JSON,
    meta_path: str = config.META_JSON,
    queue_path: str = config.QUEUE_JSON,
    apps_path: str | None = None,
) -> list[Job]:
    """Plan a N-day apply sprint from the latest jobs.json and rewrite outputs."""
    path_jobs = jobs_path
    raw = json.loads(open(path_jobs).read())
    jobs = [Job.model_validate(r) for r in raw]
    apps = apply_mod.load_applications(apps_path)
    jobs = apply_mod.merge_applications(jobs, apps)

    queued = apply_mod.plan_sprint(
        jobs, days=days, per_day=per_day, apps_path=apps_path,
    )
    # Re-merge so sprint_day / queued status land on the full job list.
    apps = apply_mod.load_applications(apps_path)
    jobs = apply_mod.merge_applications(jobs, apps)
    export(jobs, jobs_path, meta_path)
    summary = apply_mod.export_queue(jobs, queue_path, days=days)

    print(f"[sprint]   {len(queued)} jobs queued across {days} days "
          f"({per_day}/day target)")
    for day, items in sorted(summary["byDay"].items(), key=lambda kv: int(kv[0])):
        print(f"  Day {day}: {len(items)} applications")
        for item in items[:per_day]:
            print(f"    • [{item['worthScore']:3d}] {item['title']} @ {item['employer']}")
    return queued


def show_status(
    *,
    jobs_path: str = config.JOBS_JSON,
    queue_path: str = config.QUEUE_JSON,
    apps_path: str | None = None,
) -> None:
    """Print sprint progress from jobs.json + applications.json."""
    try:
        raw = json.loads(open(jobs_path).read())
        jobs = [Job.model_validate(r) for r in raw]
    except (OSError, json.JSONDecodeError):
        print("No jobs.json yet — run `gisjobs refresh` first.")
        return
    apps = apply_mod.load_applications(apps_path)
    jobs = apply_mod.merge_applications(jobs, apps)
    summary = apply_mod.sprint_summary(jobs)
    counts = summary["counts"]
    print(f"Sprint status ({summary['days']} days)")
    print(f"  new={counts.get('new', 0)}  queued={counts.get('queued', 0)}  "
          f"applied={counts.get('applied', 0)}  skipped={counts.get('skipped', 0)}  "
          f"rejected={counts.get('rejected', 0)}")
    for day, items in sorted(summary["byDay"].items(), key=lambda kv: int(kv[0])):
        done = sum(1 for i in items if i["applyStatus"] == "applied")
        print(f"  Day {day}: {done}/{len(items)} applied")
        for item in items:
            mark = {"applied": "✓", "skipped": "–", "rejected": "×"}.get(
                item["applyStatus"], "·"
            )
            print(f"    {mark} [{item['worthScore']:3d}] {item['title']} @ {item['employer']}")
    apply_mod.export_queue(jobs, queue_path)


def mark_job(
    job_id: str,
    status: str,
    *,
    notes: str | None = None,
    jobs_path: str = config.JOBS_JSON,
    meta_path: str = config.META_JSON,
    queue_path: str = config.QUEUE_JSON,
    apps_path: str | None = None,
) -> None:
    """Mark a job applied/skipped/rejected and refresh exported queue files."""
    rec = apply_mod.mark(job_id, status, notes=notes, apps_path=apps_path)
    print(f"[mark] {job_id} -> {rec['status']}")
    try:
        raw = json.loads(open(jobs_path).read())
        jobs = [Job.model_validate(r) for r in raw]
        apps = apply_mod.load_applications(apps_path)
        jobs = apply_mod.merge_applications(jobs, apps)
        export(jobs, jobs_path, meta_path)
        apply_mod.export_queue(jobs, queue_path)
    except (OSError, json.JSONDecodeError) as exc:
        print(f"[mark] status saved, but could not refresh exports: {exc}")


def _enrich(job: Job, first_seen: str) -> Job:
    """Geocode + trust-score + worth-score one extracted job and stamp its id."""
    loc_text = ", ".join(p for p in (job.city, job.state) if p)
    loc = normalize_location(loc_text)
    state = job.state if job.state in STATE_CENTROIDS else loc["state"]

    signals = {"redflags": detect_redflags(job.description)}
    trust_score, trust_reasons = score_job(job, signals)

    enriched = job.model_copy(update={
        "id": make_job_id(job.canonical_url, job.employer, job.title, state),
        # Category drives the web app's filter AND worth.py's core_gis bonus,
        # so it must be set before score_worth runs below.
        "category": classify(job.title, job.description),
        "state": state,
        "lat": job.lat if job.lat is not None else loc["lat"],
        "lng": job.lng if job.lng is not None else loc["lng"],
        "remote": job.remote or loc["remote"],
        "first_seen": job.first_seen or first_seen,
        "trust_score": trust_score,
        "trust_reasons": trust_reasons,
    })
    worth_score, worth_reasons = score_worth(enriched)
    return enriched.model_copy(update={
        "worth_score": worth_score,
        "worth_reasons": worth_reasons,
    })


def main() -> None:
    load_dotenv()
    parser = argparse.ArgumentParser(
        prog="gisjobs",
        description="Personal GIS job search client — New England + remote",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_refresh = sub.add_parser("refresh", help="Scrape, enrich, score, and export jobs")
    p_refresh.add_argument("--limit", type=int, default=200, help="Max postings to process")
    p_refresh.add_argument(
        "--no-scope", action="store_true",
        help="Keep all US jobs (skip New England + remote filter)",
    )

    p_sprint = sub.add_parser("sprint", help="Build a 7-day apply queue from current jobs")
    p_sprint.add_argument("--days", type=int, default=config.SPRINT_DAYS)
    p_sprint.add_argument("--per-day", type=int, default=config.DEFAULT_APPS_PER_DAY)

    p_mark = sub.add_parser("mark", help="Update apply status for one job id")
    p_mark.add_argument("job_id")
    p_mark.add_argument(
        "status",
        choices=[s.value for s in ApplyStatus if s != ApplyStatus.NEW],
    )
    p_mark.add_argument("--notes", default=None)

    sub.add_parser("status", help="Show sprint progress")

    args = parser.parse_args()

    if args.command == "refresh":
        refresh(limit=args.limit, scope=not args.no_scope)
    elif args.command == "sprint":
        build_sprint(days=args.days, per_day=args.per_day)
    elif args.command == "mark":
        mark_job(args.job_id, args.status, notes=args.notes)
    elif args.command == "status":
        show_status()


if __name__ == "__main__":
    main()
