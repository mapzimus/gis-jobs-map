"""Personal apply tracker + worth-ranked queue.

Persists application status in ``pipeline/data/applications.json`` (gitignored
cache dir contents; the exported ``queue.json`` is what the web app reads).

Statuses: new → queued → applied | skipped | rejected.

There is no sprint scheduling here — the queue is simply every eligible job,
strongest first. Max works down the list at his own pace and marks outcomes;
"which day was this assigned to" turned out to be process overhead, not help
(dropped 2026-08-02 at his request).
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from . import config
from .models import ApplyStatus, Job
from .tailor import recommend_variant


def applications_path(path: str | None = None) -> Path:
    return Path(path or config.APPLICATIONS_JSON)


def load_applications(path: str | None = None) -> dict[str, dict]:
    """Return ``{job_id: {status, appliedAt, notes, ...}}``."""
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
    """Stamp persisted apply status / notes onto Job records."""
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


def build_queue(
    jobs: list[Job],
    *,
    cap: int | None = None,
    apps_path: str | None = None,
    min_trust: int | None = None,
    min_worth: int | None = None,
) -> list[Job]:
    """Mark the top worthwhile jobs ``queued``, strongest first.

    Skips jobs already applied/skipped/rejected. Persists ``queued`` status
    into applications.json and returns the queued jobs sorted by worth.
    """
    cap = cap or config.QUEUE_CAP
    min_trust = config.MIN_TRUST_FOR_QUEUE if min_trust is None else min_trust
    min_worth = config.MIN_WORTH_FOR_QUEUE if min_worth is None else min_worth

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
    chosen = eligible[:cap]

    queued: list[Job] = []
    for job in chosen:
        rec = apps.get(job.id, {"jobId": job.id})
        rec.update({
            "jobId": job.id,
            "status": ApplyStatus.QUEUED.value,
            "worthScore": job.worth_score,
            "title": job.title,
            "employer": job.employer,
        })
        apps[job.id] = rec
        queued.append(job.model_copy(update={"apply_status": ApplyStatus.QUEUED}))

    save_applications(apps, apps_path)
    return queued


def queue_summary(jobs: list[Job]) -> dict:
    """Aggregate status counts for the CLI / queue.json header."""
    counts = {s.value: 0 for s in ApplyStatus}
    for job in jobs:
        counts[job.apply_status.value] = counts.get(job.apply_status.value, 0) + 1
    return {
        "counts": counts,
        "queued": counts.get("queued", 0),
        "applied": counts.get("applied", 0),
        "remaining": counts.get("queued", 0),
    }


def export_queue(jobs: list[Job], queue_path: str) -> dict:
    """Write ``queue.json`` for the web apply UI: queued first, then by worth.

    Each row carries the recommended R1-R4 resume variant so the UI can say
    which resume to reach for before the tailoring brief even runs.
    """
    summary = queue_summary(jobs)
    summary["updatedAt"] = datetime.now(timezone.utc).isoformat()
    rows = []
    for j in sorted(
        jobs,
        key=lambda j: (
            0 if j.apply_status == ApplyStatus.QUEUED else 1,
            -j.worth_score,
        ),
    ):
        variant, variant_reason = recommend_variant(j)
        rows.append({
            "id": j.id,
            "title": j.title,
            "employer": j.employer,
            "worthScore": j.worth_score,
            "trustScore": j.trust_score,
            "applyStatus": j.apply_status.value,
            "canonicalUrl": j.canonical_url,
            "sourceUrl": j.source_url,
            "remote": j.remote,
            "state": j.state,
            "country": j.country,
            "city": j.city,
            "category": j.category.value,
            "employmentType": j.employment_type,
            "salaryMin": j.salary_min,
            "salaryMax": j.salary_max,
            "resumeVariant": variant,
            "resumeVariantReason": variant_reason,
            "notes": j.notes,
        })
    summary["jobs"] = rows
    path = Path(queue_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(summary, indent=2) + "\n")
    return summary
