"""Personal apply tracker + 7-day sprint planner.

Persists application status in ``pipeline/data/applications.json`` (gitignored
cache dir contents; the exported ``queue.json`` is what the web app reads).

Statuses: new → queued → applied | skipped | rejected.
"""

from __future__ import annotations

import json
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from . import config
from .models import ApplyStatus, Job


def applications_path(path: str | None = None) -> Path:
    return Path(path or config.APPLICATIONS_JSON)


def load_applications(path: str | None = None) -> dict[str, dict]:
    """Return ``{job_id: {status, appliedAt, sprintDay, notes, ...}}``."""
    p = applications_path(path)
    if not p.exists():
        return {}
    try:
        data = json.loads(p.read_text())
    except (json.JSONDecodeError, OSError):
        return {}
    if isinstance(data, dict) and "applications" in data:
        return {a["jobId"]: a for a in data["applications"] if "jobId" in a}
    if isinstance(data, list):
        return {a["jobId"]: a for a in data if isinstance(a, dict) and "jobId" in a}
    return {}


def save_applications(apps: dict[str, dict], path: str | None = None) -> None:
    p = applications_path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "updatedAt": datetime.now(timezone.utc).isoformat(),
        "applications": sorted(apps.values(), key=lambda a: a.get("jobId", "")),
    }
    p.write_text(json.dumps(payload, indent=2) + "\n")


def merge_applications(jobs: list[Job], apps: dict[str, dict]) -> list[Job]:
    """Stamp persisted apply status / sprint day / notes onto Job records."""
    out: list[Job] = []
    for job in jobs:
        rec = apps.get(job.id)
        if not rec:
            out.append(job)
            continue
        status = rec.get("status", ApplyStatus.NEW.value)
        try:
            apply_status = ApplyStatus(status)
        except ValueError:
            apply_status = ApplyStatus.NEW
        out.append(job.model_copy(update={
            "apply_status": apply_status,
            "applied_at": rec.get("appliedAt"),
            "sprint_day": rec.get("sprintDay"),
            "notes": rec.get("notes"),
        }))
    return out


def mark(
    job_id: str,
    status: ApplyStatus | str,
    *,
    notes: str | None = None,
    apps_path: str | None = None,
) -> dict:
    """Update one job's apply status and persist. Returns the application record."""
    if isinstance(status, str):
        status = ApplyStatus(status)
    apps = load_applications(apps_path)
    rec = apps.get(job_id, {"jobId": job_id})
    rec["jobId"] = job_id
    rec["status"] = status.value
    if notes is not None:
        rec["notes"] = notes
    if status == ApplyStatus.APPLIED:
        rec["appliedAt"] = datetime.now(timezone.utc).isoformat()
    apps[job_id] = rec
    save_applications(apps, apps_path)
    return rec


def plan_sprint(
    jobs: list[Job],
    *,
    days: int | None = None,
    per_day: int | None = None,
    start: date | None = None,
    apps_path: str | None = None,
    min_trust: int | None = None,
    min_worth: int | None = None,
) -> list[Job]:
    """Pick the top worthwhile jobs and assign them across a N-day sprint.

    Skips jobs already applied/skipped/rejected. Persists ``queued`` status +
    ``sprintDay`` into applications.json. Returns the queued jobs (sorted by
    day, then worth).
    """
    days = days or config.SPRINT_DAYS
    per_day = per_day or config.DEFAULT_APPS_PER_DAY
    min_trust = config.MIN_TRUST_FOR_QUEUE if min_trust is None else min_trust
    min_worth = config.MIN_WORTH_FOR_QUEUE if min_worth is None else min_worth
    start = start or date.today()

    apps = load_applications(apps_path)
    terminal = {ApplyStatus.APPLIED, ApplyStatus.SKIPPED, ApplyStatus.REJECTED}

    eligible: list[Job] = []
    for job in jobs:
        existing = apps.get(job.id, {})
        try:
            st = ApplyStatus(existing.get("status", ApplyStatus.NEW.value))
        except ValueError:
            st = ApplyStatus.NEW
        if st in terminal:
            continue
        if job.trust_score < min_trust or job.worth_score < min_worth:
            continue
        eligible.append(job)

    eligible.sort(key=lambda j: (-j.worth_score, -j.trust_score, j.title))
    capacity = days * per_day
    chosen = eligible[:capacity]

    queued: list[Job] = []
    for i, job in enumerate(chosen):
        day = (i % days) + 1  # round-robin across days so each day gets mix
        # Better: fill day 1 first, then day 2... (front-load strongest)
        day = (i // per_day) + 1
        target_date = (start + timedelta(days=day - 1)).isoformat()
        rec = apps.get(job.id, {"jobId": job.id})
        rec.update({
            "jobId": job.id,
            "status": ApplyStatus.QUEUED.value,
            "sprintDay": day,
            "targetDate": target_date,
            "worthScore": job.worth_score,
            "title": job.title,
            "employer": job.employer,
        })
        apps[job.id] = rec
        queued.append(job.model_copy(update={
            "apply_status": ApplyStatus.QUEUED,
            "sprint_day": day,
        }))

    save_applications(apps, apps_path)
    queued.sort(key=lambda j: (j.sprint_day or 99, -j.worth_score))
    return queued


def sprint_summary(jobs: list[Job], days: int | None = None) -> dict:
    """Aggregate counts for the CLI / meta.json sprint block."""
    days = days or config.SPRINT_DAYS
    by_day: dict[int, list[dict]] = {d: [] for d in range(1, days + 1)}
    counts = {s.value: 0 for s in ApplyStatus}
    for job in jobs:
        counts[job.apply_status.value] = counts.get(job.apply_status.value, 0) + 1
        if job.sprint_day and 1 <= job.sprint_day <= days:
            by_day[job.sprint_day].append({
                "id": job.id,
                "title": job.title,
                "employer": job.employer,
                "worthScore": job.worth_score,
                "trustScore": job.trust_score,
                "applyStatus": job.apply_status.value,
                "canonicalUrl": job.canonical_url,
                "remote": job.remote,
                "state": job.state,
            })
    return {
        "days": days,
        "counts": counts,
        "byDay": {str(k): v for k, v in by_day.items()},
        "queued": counts.get("queued", 0),
        "applied": counts.get("applied", 0),
        "remaining": counts.get("queued", 0),
    }


def export_queue(jobs: list[Job], queue_path: str, days: int | None = None) -> dict:
    """Write ``queue.json`` for the web apply UI."""
    summary = sprint_summary(jobs, days=days)
    summary["updatedAt"] = datetime.now(timezone.utc).isoformat()
    summary["jobs"] = [
        {
            "id": j.id,
            "title": j.title,
            "employer": j.employer,
            "worthScore": j.worth_score,
            "trustScore": j.trust_score,
            "applyStatus": j.apply_status.value,
            "sprintDay": j.sprint_day,
            "canonicalUrl": j.canonical_url,
            "sourceUrl": j.source_url,
            "remote": j.remote,
            "state": j.state,
            "city": j.city,
            "category": j.category.value,
            "notes": j.notes,
        }
        for j in sorted(
            jobs,
            key=lambda j: (
                0 if j.apply_status == ApplyStatus.QUEUED else 1,
                j.sprint_day or 99,
                -j.worth_score,
            ),
        )
    ]
    path = Path(queue_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(summary, indent=2) + "\n")
    return summary
