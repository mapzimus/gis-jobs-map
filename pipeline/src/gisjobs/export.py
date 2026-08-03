"""Write the data contract the web app reads.

Emits ``web/public/data/jobs.json`` (list[Job], camelCase via ``by_alias``) and
``meta.json`` (lastRefresh, totals, verifiedPct, New England / remote counts,
sprint stats).
"""

from __future__ import annotations

import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from .config import NEW_ENGLAND_STATES
from .models import Job


def export(jobs: list[Job], jobs_path: str, meta_path: str) -> None:
    """Serialize jobs (``model_dump(by_alias=True)``) + derived meta to disk."""
    records = [job.model_dump(by_alias=True, mode="json") for job in jobs]

    verified = sum(1 for job in jobs if job.canonical_url)
    remote = sum(1 for job in jobs if job.remote)
    ne = sum(
        1 for job in jobs
        if job.state and job.state.upper() in NEW_ENGLAND_STATES and not job.remote
    )
    intl_remote = sum(
        1 for job in jobs if job.remote and job.country and job.country != "US"
    )
    contract = sum(
        1 for job in jobs
        if (job.employment_type or "") in ("contract", "freelance", "temporary")
    )
    by_state = Counter(job.state for job in jobs if job.state)
    by_country = Counter(job.country for job in jobs if job.country)
    by_category = Counter(job.category.value for job in jobs)
    by_status = Counter(job.apply_status.value for job in jobs)
    meta = {
        "lastRefresh": datetime.now(timezone.utc).isoformat(),
        "total": len(jobs),
        "verifiedPct": round(100 * verified / len(jobs), 1) if jobs else 0.0,
        "remoteCount": remote,
        "newEnglandCount": ne,
        "intlRemoteCount": intl_remote,
        "contractCount": contract,
        "byState": dict(sorted(by_state.items())),
        "byCountry": dict(sorted(by_country.items())),
        "byCategory": dict(sorted(by_category.items())),
        "byApplyStatus": dict(sorted(by_status.items())),
        "avgWorth": (
            round(sum(j.worth_score for j in jobs) / len(jobs), 1) if jobs else 0.0
        ),
        "scope": "new_england_plus_remote_worldwide",
    }

    for path, payload in ((jobs_path, records), (meta_path, meta)):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        Path(path).write_text(json.dumps(payload, indent=2) + "\n")
