"""Discovery: build candidate jobs from multiple surfaces.

Sources (see PLAN.md -> "Canonical-source strategy", step 1): Firecrawl search,
the USAJOBS API, and optional Firecrawl ``map`` over GIS boards. Output is a
list of :class:`~gisjobs.models.Candidate` for ``resolve.py``.
"""

from __future__ import annotations

from .models import Candidate


def discover(limit: int = 50) -> list[Candidate]:
    """Return up to ``limit`` candidate postings from all enabled sources."""
    raise NotImplementedError("Build on brontosaurus — see PLAN.md, Phase B.")
