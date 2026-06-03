"""Extract structured fields from a canonical posting.

Prefer the ATS JSON API where available; otherwise use Firecrawl
``scrape``/``extract`` with a JSON schema derived from ``models.Job``.
See PLAN.md -> "Canonical-source strategy", step 3.
"""

from __future__ import annotations

from .models import Candidate, Job


def extract(candidate: Candidate) -> Job | None:
    """Turn one resolved candidate into a (partial) Job, or ``None`` on failure.

    Geocoding and trust scoring happen downstream (geocode.py, score.py), so the
    Job returned here may have placeholder location/trust fields.
    """
    raise NotImplementedError("Build on brontosaurus — see PLAN.md, Phase B.")
