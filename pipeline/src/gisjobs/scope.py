"""Geographic scope: New England on-site/hybrid OR remote (anywhere).

A posting is in-scope when:
  * ``remote`` is True (including international remote), OR
  * its USPS ``state`` is in New England (CT, MA, ME, NH, RI, VT).

Everything else is dropped before export so the personal client stays focused.
"""

from __future__ import annotations

from .config import NEW_ENGLAND_STATES
from .models import Job


def in_scope(job: Job) -> bool:
    """Return True if this job matches the personal New England + remote filter."""
    if job.remote:
        return True
    if job.state and job.state.upper() in NEW_ENGLAND_STATES:
        return True
    return False


def filter_scope(jobs: list[Job]) -> list[Job]:
    """Keep only New England or remote postings."""
    return [j for j in jobs if in_scope(j)]
