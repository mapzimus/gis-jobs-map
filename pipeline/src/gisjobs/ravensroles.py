"""Raven's Roles — key-free GIS / env / natural-resources job board.

Public JSON dump at ``https://www.ravensroles.com/api/jobs`` (no auth).
Each row already carries employer apply URL, pay, section, and lat/lng —
so discovery + extract need no Firecrawl and no second fetch.

Geography: keep New England on-site/hybrid and anything labeled remote;
nationwide on-site GIS is out of profile (docs/search-profile.md) and is
dropped here so it does not crowd the candidate budget.
"""

from __future__ import annotations

import logging
import re
from typing import Any

import httpx

from . import config
from .classify import data_title_lacks_geo, is_relevant
from .geocode import normalize_location
from .models import Candidate, SourceType

log = logging.getLogger(__name__)

VENDOR = "ravensroles"
USER_AGENT = "gis-jobs-atlas/0.1 (+https://github.com/mapzimus/gis-jobs-map)"
_TIMEOUT = 45.0

# Word-boundary remote-work phrases. ``remote sensing`` is a discipline, not WFH.
_REMOTE_WORK_RE = re.compile(
    r"(?i)(?<![\w-])(?:remote(?!\s*sensing)|work[\s-]?from[\s-]?home|wfh|"
    r"telework|telecommute)(?![\w-])"
)


def discover_ravens_roles(limit: int) -> list[Candidate]:
    """Fetch the public dump; relevance-gate; keep NE + remote; cap."""
    if limit <= 0:
        return []

    url = config.RAVENS_ROLES_API_URL
    try:
        with httpx.Client(
            timeout=_TIMEOUT,
            follow_redirects=True,
            headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
        ) as client:
            resp = client.get(url)
            resp.raise_for_status()
            rows = resp.json()
    except (httpx.HTTPError, ValueError) as exc:
        log.warning("Raven's Roles unavailable: %s", exc)
        return []

    if not isinstance(rows, list):
        log.warning("Raven's Roles: unexpected payload type %s", type(rows).__name__)
        return []

    out: list[Candidate] = []
    seen: set[str] = set()
    for row in rows:
        if not isinstance(row, dict):
            continue
        cand = _candidate(row)
        if cand is None:
            continue
        key = cand.source_url.rstrip("/").split("?")[0].lower()
        if key in seen:
            continue
        seen.add(key)
        out.append(cand)

    log.info("Raven's Roles: %d NE/remote gated candidates of %d rows", len(out), len(rows))
    return out[:limit]


def _candidate(row: dict[str, Any]) -> Candidate | None:
    title = _clean(row.get("Job Title"))
    apply_url = _clean(row.get("Job Link"))
    if not title or not apply_url:
        return None
    if not apply_url.startswith(("http://", "https://")):
        return None

    employer = _clean(row.get("Employer"))
    location = _clean(row.get("Location"))
    section = _clean(row.get("Section"))
    pay = _clean(row.get("Pay"))
    job_type = _clean(row.get("Job Type"))
    posted = _clean(row.get("Posted Date"))

    # Section + pay give classify enough signal without a description body.
    desc = " · ".join(p for p in (section, pay, location, employer) if p)
    if not is_relevant(title, desc):
        return None
    if data_title_lacks_geo(title, desc):
        return None

    loc = normalize_location(location or "")
    remote = bool(loc.get("remote")) or _is_remote_text(location, title, pay)
    state = (loc.get("state") or "").upper() or None
    in_ne = bool(state and state in config.NEW_ENGLAND_STATES)
    if not (in_ne or remote):
        return None

    sal_max = _safe_float(row.get("MaxAnnualSalary"))
    lat = _safe_float(row.get("Latitude"))
    lng = _safe_float(row.get("Longitude"))

    payload = {
        "title": title,
        "employer": employer or "Unknown",
        "location": location,
        "description": desc,
        "salary_min": None,
        "salary_max": sal_max,
        "salary_text": pay,
        "posted": posted,
        "remote": remote,
        "employment_type": job_type,
        "vendor": VENDOR,
        "section": section,
        "lat": lat,
        "lng": lng,
        # Credit the board that aggregated this NeoGov / agency listing.
        "board_url": "https://www.ravensroles.com/",
    }
    return Candidate(
        source_url=apply_url,
        source_type=SourceType.BOARD,
        ats_vendor=VENDOR,
        canonical_url=apply_url,
        raw_title=title,
        raw_snippet=employer,
        payload=payload,
    )


def _clean(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _safe_float(value: Any) -> float | None:
    if value is None or value == "":
        return None
    try:
        num = float(value)
    except (TypeError, ValueError):
        return None
    if num != num:  # NaN
        return None
    return num


def _is_remote_text(*parts: Any) -> bool:
    blob = " ".join(_clean(p) or "" for p in parts)
    return bool(_REMOTE_WORK_RE.search(blob))
