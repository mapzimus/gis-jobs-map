"""Write the data contract the web app reads.

Emits ``web/public/data/jobs.json`` (list[Job], camelCase via ``by_alias``) and
``meta.json`` (lastRefresh, totals, verifiedPct, per-state counts).
See PLAN.md -> "The data contract" and docs/data-contract.md.
"""

from __future__ import annotations

from .models import Job


def export(jobs: list[Job], jobs_path: str, meta_path: str) -> None:
    """Serialize jobs (``model_dump(by_alias=True)``) + derived meta to disk."""
    raise NotImplementedError("Build on brontosaurus — see PLAN.md, Phase B.")
