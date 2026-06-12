"""Write the data contract the web app reads.

Emits ``web/public/data/jobs.json`` (list[Job], camelCase via ``by_alias``) and
``meta.json`` (lastRefresh, total, verifiedPct, per-state counts).
See PLAN.md -> "The data contract" and docs/data-contract.md.
"""

from __future__ import annotations

import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from .models import Job


def export(jobs: list[Job], jobs_path: str, meta_path: str) -> None:
    """Serialize jobs (``model_dump(by_alias=True)``) + derived meta to disk."""
    records = [job.model_dump(by_alias=True, mode="json") for job in jobs]

    verified = sum(1 for job in jobs if job.canonical_url)
    by_state = Counter(job.state for job in jobs if job.state)
    meta = {
        "lastRefresh": datetime.now(timezone.utc).isoformat(),
        "total": len(jobs),
        "verifiedPct": round(100 * verified / len(jobs), 1) if jobs else 0.0,
        "byState": dict(sorted(by_state.items())),
    }

    for path, payload in ((jobs_path, records), (meta_path, meta)):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        Path(path).write_text(json.dumps(payload, indent=2) + "\n")
