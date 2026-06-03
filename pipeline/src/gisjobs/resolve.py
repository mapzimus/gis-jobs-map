"""Resolve candidates to their CANONICAL employer/ATS source, then dedupe.

Detect the ATS from the URL (``config.ATS_PATTERNS``), prefer its public JSON
API (``config.ATS_API_TEMPLATES``) over scraping, follow aggregator->employer
redirects, and merge near-duplicates (``rapidfuzz``) keyed on normalized
``employer + title + state``. See PLAN.md -> "Canonical-source strategy".
"""

from __future__ import annotations

from .models import Candidate


def detect_ats(url: str) -> str | None:
    """Return the ATS vendor for a URL, or ``None`` (tldextract + ATS_PATTERNS)."""
    raise NotImplementedError("Build on brontosaurus — see PLAN.md.")


def resolve(candidates: list[Candidate]) -> list[Candidate]:
    """Attach canonical_url / source_type / ats_vendor and dedupe the list."""
    raise NotImplementedError("Build on brontosaurus — see PLAN.md.")
