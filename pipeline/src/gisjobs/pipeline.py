"""Pipeline orchestrator + CLI entrypoint (``gisjobs``).

Flow: discover -> resolve -> extract -> geocode -> score -> worth ->
scope filter -> dedupe -> merge apply state -> export.

Personal client commands::

    uv run gisjobs refresh --limit 200
    uv run gisjobs queue --cap 30
    uv run gisjobs mark <job-id> applied
    uv run gisjobs tailor <job-id>
    uv run gisjobs status
"""

from __future__ import annotations

import argparse
import json
import logging
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

from dotenv import load_dotenv

from . import adzuna
from . import apifyjobs
from . import apply as apply_mod
from . import config
from . import freeapis
from .classify import classify
from .discover import discover
from .export import export
from .extract import extract
from .geocode import (
    COUNTRY_CENTROIDS,
    STATE_CENTROIDS,
    is_state_or_country_centroid,
    lookup_employer_hq,
    normalize_location,
    spread_colocated_pins,
)
from .models import ApplyStatus, Job, SourceType, make_job_id
from .resolve import dedupe_jobs, resolve
from .scope import filter_scope
from .score import detect_redflags, score_job
from .tailor import write_brief
from .worth import score_worth

# Vendors whose extraction is a free API/JSON call. Everything else falls back
# to metered Firecrawl extraction and must be budgeted.
_API_VENDORS = {
    "greenhouse", "lever", "ashby", "bamboo", "workday", "remoteboard",
    "adzuna",  # inline payload
    *freeapis.INLINE_VENDORS,
}


def refresh(
    limit: int = 50,
    jobs_path: str = config.JOBS_JSON,
    meta_path: str = config.META_JSON,
    queue_path: str = config.QUEUE_JSON,
    apps_path: str | None = None,
    scope: bool = True,
) -> list[Job]:
    """Run the full pipeline and write the data files. Returns the jobs."""
    if not adzuna.enabled():
        gap = adzuna.credential_gap() or "Adzuna is not configured."
        print(f"[WARN]     {gap}")
    if not config.JSEARCH_API_KEY:
        print(
            "[WARN]     JSEARCH_API_KEY is NOT set in this environment.\n"
            "[WARN]     That is the #1 free source for Google/LinkedIn + intl jobs.\n"
            "[WARN]     Add repo secret JSEARCH_API_KEY (RapidAPI key) and re-run.\n"
            "[WARN]     Alias RAPIDAPI_KEY also works."
        )

    print(f"[discover] up to {limit} candidates ...")
    candidates = discover(limit=limit, scope=scope)
    print(f"[resolve]  {len(candidates)} candidates -> canonical sources ...")
    candidates = resolve(candidates)

    # Budget the metered path: API-backed candidates extract for free, but
    # aggregator/unknown sources need a Firecrawl call each. The free plan is
    # ~20 req/min, so a refresh keeps only the first N of those.
    api_backed = [
        c for c in candidates
        if c.ats_vendor in _API_VENDORS or c.source_type == SourceType.GOV
    ]
    metered = [
        c for c in candidates
        if not (c.ats_vendor in _API_VENDORS or c.source_type == SourceType.GOV)
    ]
    # Spend the Firecrawl extract budget on New England hints FIRST — Indeed /
    # NeoGov / Boston aggregator hits — before Redlands remote noise.
    metered.sort(key=lambda c: (0 if _looks_new_england(c) else 1))
    if len(metered) > config.FIRECRAWL_MAX_EXTRACTS:
        print(
            f"[extract]  capping metered extractions "
            f"{len(metered)} -> {config.FIRECRAWL_MAX_EXTRACTS} (Firecrawl budget)"
        )
        metered = metered[: config.FIRECRAWL_MAX_EXTRACTS]
    candidates = api_backed + metered

    print(f"[extract]  {len(candidates)} resolved candidates ...")
    jobs: list[Job] = []
    skipped = 0
    first_seen = datetime.now(timezone.utc).isoformat()
    # Extraction is one HTTP round trip per candidate for the detail-fetching
    # vendors (USAJOBS, BambooHR, Workday) — run it concurrently. Board
    # fetches underneath are memoized, so threads share those.
    with ThreadPoolExecutor(max_workers=8) as pool:
        partials = list(pool.map(extract, candidates))
    for partial in partials:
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

    before = len(jobs)
    jobs = _prefer_local(jobs)
    if before != len(jobs):
        print(
            f"[balance]  capped remote-elsewhere "
            f"{before} -> {len(jobs)} (keep all NE, ≤{config.REMOTE_ELSEWHERE_CAP} remote)"
        )

    apps = apply_mod.load_applications(apps_path)
    jobs = apply_mod.merge_applications(jobs, apps)

    # Fan out co-located city pins so 40× "Boston, MA" isn't one marker.
    jobs = spread_colocated_pins(jobs)

    export(jobs, jobs_path, meta_path)
    apply_mod.export_queue(jobs, queue_path)
    verified = sum(1 for j in jobs if j.canonical_url)
    print(f"[export]   {len(jobs)} jobs ({verified} verified) -> {jobs_path}")

    # main's guarded form: j.state may be None, and casing varies by source.
    ne = sum(
        1 for j in jobs
        if j.state and j.state.upper() in config.NEW_ENGLAND_STATES
    )
    print(f"[export]   {ne} in New England, {len(jobs) - ne} remote/elsewhere")
    if not config.JSEARCH_API_KEY:
        print(
            "[WARN]     Count stays flat without JSearch — add JSEARCH_API_KEY."
        )
    if adzuna.credentials_rejected():
        print(
            "[WARN]     Adzuna REJECTED the credentials — check ADZUNA_APP_ID / "
            "ADZUNA_APP_KEY for a typo.\n"
            "[WARN]     That is the best New England municipal source, which "
            "is why the count above is low. Run `gisjobs doctor`."
        )
    elif ne == 0 and not adzuna.enabled():
        print(
            "[WARN]     No New England jobs, and Adzuna is not configured — "
            "set ADZUNA_APP_ID / ADZUNA_APP_KEY. Run `gisjobs doctor`."
        )
    return jobs


_NE_HINT_TOKENS = (
    "boston", "massachusetts", "cambridge", "worcester", "springfield",
    "salem", "providence", "hartford", "manchester", "burlington",
    "new england", "new hampshire", "rhode island", "connecticut", "vermont",
    "maine", "governmentjobs.com", "city of boston", "mapc", "ctps",
)


def _looks_new_england(candidate) -> bool:
    """Heuristic: title/snippet/URL suggests a New England posting."""
    blob = " ".join(
        filter(None, [candidate.raw_title, candidate.raw_snippet, candidate.source_url])
    ).lower()
    return any(tok in blob for tok in _NE_HINT_TOKENS)


def _prefer_local(jobs: list[Job]) -> list[Job]:
    """Keep every New England job; cap remotes and AI/SaaS flood."""
    local: list[Job] = []
    remote: list[Job] = []
    for job in jobs:
        if job.state and job.state.upper() in config.NEW_ENGLAND_STATES:
            local.append(job)
        else:
            remote.append(job)
    remote.sort(key=lambda j: j.worth_score, reverse=True)
    combined = local + remote[: config.REMOTE_ELSEWHERE_CAP]
    return _cap_ai_software(combined)


def _cap_ai_software(jobs: list[Job]) -> list[Job]:
    """Limit R4 AI/SaaS volume so Jooble Boston AI Engineers don't bury GIS.

    Prefer AI titles/descriptions with a geospatial signal, then worth score.
    Non-AI jobs are untouched.
    """
    from .models import Category

    ai = [j for j in jobs if j.category == Category.AI_SOFTWARE]
    if len(ai) <= config.AI_SOFTWARE_CAP:
        return jobs

    def _ai_rank(job: Job) -> tuple[int, int]:
        blob = f"{job.title or ''} {(job.description or '')[:400]}".lower()
        geo = 1 if any(
            k in blob
            for k in (
                "gis", "geospatial", "spatial", "arcgis", "postgis",
                "mapping", "cartograph", "lidar",
            )
        ) else 0
        return (geo, job.worth_score)

    keep_ids = {j.id for j in sorted(ai, key=_ai_rank, reverse=True)[: config.AI_SOFTWARE_CAP]}
    out = [j for j in jobs if j.category != Category.AI_SOFTWARE or j.id in keep_ids]
    dropped = len(ai) - len(keep_ids)
    if dropped:
        print(
            f"[balance]  capped AI/SaaS {len(ai)} -> {len(keep_ids)} "
            f"(≤{config.AI_SOFTWARE_CAP}; prefer geo-flavored R4)"
        )
    return out

def build_queue_cmd(
    *,
    cap: int | None = None,
    jobs_path: str = config.JOBS_JSON,
    meta_path: str = config.META_JSON,
    queue_path: str = config.QUEUE_JSON,
    apps_path: str | None = None,
) -> list[Job]:
    """Rank the current jobs.json into a worth-ordered apply queue."""
    raw = json.loads(open(jobs_path).read())
    jobs = [Job.model_validate(r) for r in raw]
    apps = apply_mod.load_applications(apps_path)
    jobs = apply_mod.merge_applications(jobs, apps)

    queued = apply_mod.build_queue(jobs, cap=cap, apps_path=apps_path)
    apps = apply_mod.load_applications(apps_path)
    jobs = apply_mod.merge_applications(jobs, apps)
    export(jobs, jobs_path, meta_path)
    apply_mod.export_queue(jobs, queue_path)

    print(f"[queue]    {len(queued)} jobs queued (worth-ranked, no schedule)")
    for job in queued[:15]:
        print(f"    • [{job.worth_score:3d}] {job.title} @ {job.employer}")
    if len(queued) > 15:
        print(f"    … and {len(queued) - 15} more")
    return queued


def tailor_cmd(
    job_id: str,
    *,
    jobs_path: str = config.JOBS_JSON,
    out_dir: str = "data/tailor",
) -> None:
    """Write an honest tailoring brief for one job (guardrails included)."""
    try:
        raw = json.loads(open(jobs_path).read())
    except (OSError, json.JSONDecodeError):
        print("No jobs.json yet — run `gisjobs refresh` first.")
        return
    jobs = {r.get("id"): r for r in raw}
    rec = jobs.get(job_id)
    if rec is None:
        print(f"[tailor] no job with id {job_id!r} in {jobs_path}")
        return
    job = Job.model_validate(rec)
    path = write_brief(job, out_dir=out_dir)
    print(f"[tailor] {job.title} @ {job.employer}")
    print(f"[tailor] brief -> {path}")


def run_doctor() -> bool:
    """Report which discovery sources are configured, and verify Adzuna.

    Exists because a mistyped credential is otherwise indistinguishable from
    "there are no New England jobs" — every query fails the same silent way.
    Returns True when nothing is broken.
    """
    print("Discovery sources\n")
    print("  ATS boards        always on (no key)")
    print("  Remote boards     always on (no key)")
    print("  Raven's Roles     always on (no key) — GIS/env NeoGov dump")

    def _state(name: str, value: str | bool, why: str) -> None:
        configured = bool(value) if not isinstance(value, bool) else value
        print(f"  {name:18}{'configured' if configured else 'NOT SET':<11} {why}")

    _state("USAJOBS", config.USAJOBS_API_KEY, "federal postings")
    _state("Firecrawl", config.FIRECRAWL_API_KEY, "open-web search (metered)")
    _state("Anthropic", config.ANTHROPIC_API_KEY, "LLM scam classifier")
    print()
    print("  Apify (Indeed / LinkedIn scrapers)")
    for name, configured, why in apifyjobs.status_lines():
        _state(name, configured, why)
    if config.APIFY_TOKEN and not (
        config.APIFY_INDEED_TASK or config.APIFY_INDEED_ACTOR
        or config.APIFY_LINKEDIN_TASK or config.APIFY_LINKEDIN_ACTOR
    ):
        print(
            "\n  !! APIFY_TOKEN is set but no task/actor ids.\n"
            "     Add APIFY_INDEED_TASK and/or APIFY_LINKEDIN_TASK\n"
            "     (Apify console → Task → API → task ID)."
        )
    print()
    print("  Free job APIs")
    for name, configured, why in freeapis.status_lines():
        _state(name, configured, why)
    if not config.JSEARCH_API_KEY:
        print(
            "\n  !! JSearch is the biggest free lift for Google/LinkedIn jobs.\n"
            "     Add Actions secret JSEARCH_API_KEY (RapidAPI key), or alias\n"
            "     RAPIDAPI_KEY. Then re-run Refresh."
        )
    if config.CAREERONESTOP_USER_ID and config.CAREERONESTOP_API_KEY:
        print(
            "\n  CareerOneStop keys are set — if refresh logs 401, the token is\n"
            "  wrong or swapped with USER_ID. Paste the API Token (not the\n"
            "  UserID) into CAREERONESTOP_API_KEY; strip any leading 'Bearer '."
        )

    print()
    ok, message = adzuna.preflight()
    print(f"  {'OK ' if ok else '>> '}{message}")
    if not ok:
        print(
            "\n  Adzuna is the strongest source for New England towns, state\n"
            "  agencies and consultancies (NeoGov/iCIMS). Free keyed APIs\n"
            "  (JSearch / Jooble / Findwork / CareerOneStop) and The Muse\n"
            "  widen coverage; Firecrawl site: Indeed/governmentjobs helps\n"
            "  a little. Until Adzuna works, on-site NE stays thinner.\n"
            "  Free Adzuna key: https://developer.adzuna.com/"
        )
    return ok


def show_status(
    *,
    jobs_path: str = config.JOBS_JSON,
    queue_path: str = config.QUEUE_JSON,
    apps_path: str | None = None,
) -> None:
    """Print queue progress from jobs.json + applications.json."""
    try:
        raw = json.loads(open(jobs_path).read())
        jobs = [Job.model_validate(r) for r in raw]
    except (OSError, json.JSONDecodeError):
        print("No jobs.json yet — run `gisjobs refresh` first.")
        return
    apps = apply_mod.load_applications(apps_path)
    jobs = apply_mod.merge_applications(jobs, apps)
    summary = apply_mod.queue_summary(jobs)
    counts = summary["counts"]
    print("Apply queue status")
    print(f"  new={counts.get('new', 0)}  queued={counts.get('queued', 0)}  "
          f"applied={counts.get('applied', 0)}  skipped={counts.get('skipped', 0)}  "
          f"rejected={counts.get('rejected', 0)}")
    queued = [j for j in jobs if j.apply_status == ApplyStatus.QUEUED]
    queued.sort(key=lambda j: -j.worth_score)
    for job in queued[:15]:
        print(f"    · [{job.worth_score:3d}] {job.title} @ {job.employer}")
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
    # Prefer the raw location label (it can carry a country the city/state
    # pair cannot express); fall back to rebuilding from parsed fields.
    loc_text = job.location_label or ", ".join(p for p in (job.city, job.state) if p)
    loc = normalize_location(loc_text)
    state = job.state if job.state in STATE_CENTROIDS else loc["state"]
    country = job.country or loc["country"]

    lat = job.lat if job.lat is not None else loc["lat"]
    lng = job.lng if job.lng is not None else loc["lng"]
    if lat is None and country and country != "US":
        # Non-US employers pin at their country centroid so the globe can show
        # them. US jobs without a state stay unpinned — a mid-Kansas dot for
        # every "United States" remote job would be noise, not information.
        centroid = COUNTRY_CENTROIDS.get(country)
        if centroid:
            lat, lng = centroid

    # Remote with no usable pin, or vague US-only centroid → prefer known
    # employer HQ (Esri→Redlands). Never override a real city pin or a
    # non-US country pin (Portugal ICEYE must stay in PT, not Espoo HQ).
    remote = job.remote or loc["remote"]
    if lat is None:
        hq = lookup_employer_hq(job.employer)
        if hq:
            lat, lng = hq
    elif (
        remote
        and country in (None, "US")
        and lng is not None
        and is_state_or_country_centroid(lat, lng)
    ):
        hq = lookup_employer_hq(job.employer)
        if hq:
            lat, lng = hq

    signals = {"redflags": detect_redflags(job.description)}
    trust_score, trust_reasons = score_job(job, signals)

    enriched = job.model_copy(update={
        "id": make_job_id(job.canonical_url, job.employer, job.title, state),
        # Category drives the web app's filter AND worth.py's core_gis bonus,
        # so it must be set before score_worth runs below.
        "category": classify(job.title, job.description),
        "state": state,
        "country": country,
        "lat": lat,
        "lng": lng,
        "remote": remote,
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
    # Per-source discovery counts (the funnel) log at INFO — surface them in
    # the CLI so a refresh explains where its candidates came from.
    logging.basicConfig(level=logging.INFO, format="%(levelname).1s %(name)s: %(message)s")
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

    p_queue = sub.add_parser("queue", help="Rank current jobs into the apply queue")
    p_queue.add_argument("--cap", type=int, default=config.QUEUE_CAP)

    p_mark = sub.add_parser("mark", help="Update apply status for one job id")
    p_mark.add_argument("job_id")
    p_mark.add_argument(
        "status",
        choices=[s.value for s in ApplyStatus if s != ApplyStatus.NEW],
    )
    p_mark.add_argument("--notes", default=None)

    p_tailor = sub.add_parser(
        "tailor", help="Write an R1-R4 tailoring brief for one job id"
    )
    p_tailor.add_argument("job_id")
    p_tailor.add_argument("--out", default="data/tailor")

    sub.add_parser("status", help="Show apply-queue progress")
    sub.add_parser("doctor", help="Check which discovery sources are configured")

    args = parser.parse_args()

    if args.command == "refresh":
        refresh(limit=args.limit, scope=not args.no_scope)
    elif args.command == "queue":
        build_queue_cmd(cap=args.cap)
    elif args.command == "mark":
        mark_job(args.job_id, args.status, notes=args.notes)
    elif args.command == "tailor":
        tailor_cmd(args.job_id, out_dir=args.out)
    elif args.command == "doctor":
        run_doctor()
    elif args.command == "status":
        show_status()


if __name__ == "__main__":
    main()
