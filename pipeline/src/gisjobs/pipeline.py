"""Pipeline orchestrator + CLI entrypoint (``gisjobs``).

Flow: discover -> resolve -> extract -> geocode -> score -> dedupe -> export.

Run::

    uv run gisjobs refresh --limit 50
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone

from dotenv import load_dotenv

from . import config
from .discover import discover
from .export import export
from .extract import extract
from .geocode import STATE_CENTROIDS, normalize_location
from .models import Job, make_job_id
from .resolve import dedupe_jobs, resolve
from .score import detect_redflags, score_job


def refresh(
    limit: int = 50,
    jobs_path: str = config.JOBS_JSON,
    meta_path: str = config.META_JSON,
) -> list[Job]:
    """Run the full pipeline and write the data files. Returns the jobs."""
    print(f"[discover] up to {limit} candidates ...")
    candidates = discover(limit=limit)
    print(f"[resolve]  {len(candidates)} candidates -> canonical sources ...")
    candidates = resolve(candidates)

    print(f"[extract]  {len(candidates)} resolved candidates ...")
    jobs: list[Job] = []
    skipped = 0
    first_seen = datetime.now(timezone.utc).isoformat()
    for cand in candidates:
        partial = extract(cand)
        if partial is None:
            skipped += 1  # logged below — no silent truncation (PLAN.md Risks)
            continue
        jobs.append(_enrich(partial, first_seen))
    if skipped:
        print(f"[extract]  skipped {skipped} candidates (extraction failed)")

    before = len(jobs)
    jobs = dedupe_jobs(jobs)
    if before != len(jobs):
        print(f"[dedupe]   {before} -> {len(jobs)} jobs")

    export(jobs, jobs_path, meta_path)
    verified = sum(1 for j in jobs if j.canonical_url)
    print(f"[export]   {len(jobs)} jobs ({verified} verified) -> {jobs_path}")
    return jobs


def _enrich(job: Job, first_seen: str) -> Job:
    """Geocode + trust-score one extracted job and stamp its stable id."""
    loc_text = ", ".join(p for p in (job.city, job.state) if p)
    loc = normalize_location(loc_text)
    # trust an already-valid USPS code from the extractor; else use the parse
    state = job.state if job.state in STATE_CENTROIDS else loc["state"]

    signals = {"redflags": detect_redflags(job.description)}
    trust_score, trust_reasons = score_job(job, signals)

    return job.model_copy(update={
        "id": make_job_id(job.canonical_url, job.employer, job.title, state),
        "state": state,
        "lat": job.lat if job.lat is not None else loc["lat"],
        "lng": job.lng if job.lng is not None else loc["lng"],
        "remote": job.remote or loc["remote"],
        "first_seen": job.first_seen or first_seen,
        "trust_score": trust_score,
        "trust_reasons": trust_reasons,
    })


def main() -> None:
    load_dotenv()
    parser = argparse.ArgumentParser(prog="gisjobs", description="GIS Jobs Atlas pipeline")
    sub = parser.add_subparsers(dest="command", required=True)
    p_refresh = sub.add_parser("refresh", help="Scrape, enrich, score, and export jobs")
    p_refresh.add_argument("--limit", type=int, default=50, help="Max postings to process")
    args = parser.parse_args()

    if args.command == "refresh":
        refresh(limit=args.limit)


if __name__ == "__main__":
    main()
