"""Key-free remote job boards: international + contract remote discovery.

Five public JSON feeds, no auth, fetched concurrently once per refresh
(``config.REMOTE_BOARD_SOURCES``). This is the surface that finds remote roles
at non-US employers and one-off contract gigs — both explicitly wanted
(docs/search-profile.md).

Two kinds of feed, two gates:

* Query-filtered feeds (Remotive ``search=``, Jobicy ``tag=``) already lean
  geospatial, so candidates pass the broad
  :func:`~gisjobs.classify.is_relevant` gate (data + planning lanes count).
* Firehose feeds (Himalayas ~95k jobs, Arbeitnow, RemoteOK) would flood the
  corpus with every remote data-analyst job on the internet, so they demand a
  geospatial signal via :func:`~gisjobs.classify.is_geospatial`.

API citizenship: Jobicy and RemoteOK grant access on the condition that
listings credit them and link to their pages — which is exactly what keeping
the board page as ``source_url`` does. Salaries are only trusted when the feed
gives structured yearly numbers; free-text salaries are parsed downstream.
"""

from __future__ import annotations

import logging
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

import httpx

from . import config
from .classify import is_geospatial, is_relevant
from .models import Candidate, SourceType

log = logging.getLogger(__name__)

USER_AGENT = "gis-jobs-atlas/0.1 (+https://github.com/mapzimus/gis-jobs-map)"
_TIMEOUT = 20.0
_WORKERS = 5


def discover_remote_boards(limit: int) -> list[Candidate]:
    """Fetch every configured feed concurrently; gate, dedupe, and cap."""
    if limit <= 0 or not config.REMOTE_BOARD_SOURCES:
        return []

    with ThreadPoolExecutor(max_workers=_WORKERS) as pool:
        per_source = list(pool.map(_fetch_source, config.REMOTE_BOARD_SOURCES))

    out: list[Candidate] = []
    seen: set[str] = set()
    for group in per_source:
        for cand in group:
            key = cand.source_url.split("?")[0].rstrip("/")
            if key in seen:
                continue
            seen.add(key)
            out.append(cand)
    log.info(
        "Remote boards: %d relevant candidates across %d feeds",
        len(out), len(per_source),
    )
    return out[:limit]


def _fetch_source(source: dict) -> list[Candidate]:
    provider, url, gate = source["provider"], source["url"], source["gate"]
    try:
        resp = httpx.get(
            url,
            timeout=_TIMEOUT,
            follow_redirects=True,
            headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
        )
        resp.raise_for_status()
        payload = resp.json()
    except (httpx.HTTPError, ValueError) as exc:
        log.warning("Remote board %s unavailable: %s", provider, exc)
        return []

    keep: list[Candidate] = []
    for rec in _normalize(provider, payload):
        title = rec.get("title") or ""
        desc = (rec.get("description") or "")[:4000]
        relevant = (
            is_relevant(title, desc, strict=True)
            if gate == "relevant"
            else is_geospatial(title, desc, strict=True)
        )
        if not relevant or not rec.get("url"):
            continue
        keep.append(Candidate(
            source_url=rec["url"],
            source_type=SourceType.BOARD,
            ats_vendor="remoteboard",
            canonical_url=rec["url"],
            raw_title=title,
            raw_snippet=rec.get("employer"),
            payload=rec,
        ))
    return keep


# --- Per-provider normalization (field names pinned against live responses) ---

def _normalize(provider: str, payload) -> list[dict]:
    try:
        if provider == "remotive":
            return [_from_remotive(j) for j in payload.get("jobs") or []]
        if provider == "jobicy":
            return [_from_jobicy(j) for j in payload.get("jobs") or []]
        if provider == "himalayas":
            return [_from_himalayas(j) for j in payload.get("jobs") or []]
        if provider == "arbeitnow":
            return [_from_arbeitnow(j) for j in payload.get("data") or []]
        if provider == "remoteok":
            # First element is the API's legal notice, not a job.
            items = payload if isinstance(payload, list) else []
            return [_from_remoteok(j) for j in items if isinstance(j, dict) and j.get("position")]
    except (AttributeError, TypeError, KeyError, IndexError) as exc:
        log.warning("Remote board %s payload shape changed: %s", provider, exc)
    return []


def _from_remotive(j: dict) -> dict:
    return {
        "provider": "remotive",
        "title": j.get("title"),
        "employer": j.get("company_name"),
        "url": j.get("url"),
        "location": j.get("candidate_required_location") or "Remote",
        "description": j.get("description") or "",
        "salary_text": j.get("salary") or "",
        "posted_date": _date_prefix(j.get("publication_date")),
        "employment_type": _norm_type(j.get("job_type")),
    }


def _from_jobicy(j: dict) -> dict:
    types = j.get("jobType")
    first_type = types[0] if isinstance(types, list) and types else types
    return {
        "provider": "jobicy",
        "title": j.get("jobTitle"),
        "employer": j.get("companyName"),
        "url": j.get("url"),
        "location": j.get("jobGeo") or "Remote",
        "description": j.get("jobDescription") or j.get("jobExcerpt") or "",
        "salary_min": j.get("annualSalaryMin"),
        "salary_max": j.get("annualSalaryMax"),
        "posted_date": _date_prefix(j.get("pubDate")),
        "employment_type": _norm_type(first_type),
    }


def _from_himalayas(j: dict) -> dict:
    restrictions = j.get("locationRestrictions") or []
    location = ", ".join(restrictions) if restrictions else "Worldwide"
    # Salaries are only meaningful when yearly; "80 hourly" must not become
    # salary_min=80 dollars a year.
    yearly = str(j.get("salaryPeriod") or "").lower().startswith("year")
    return {
        "provider": "himalayas",
        "title": j.get("title"),
        "employer": j.get("companyName"),
        "url": j.get("guid") or j.get("applicationLink"),
        "location": location,
        "description": j.get("description") or j.get("excerpt") or "",
        "salary_min": j.get("minSalary") if yearly else None,
        "salary_max": j.get("maxSalary") if yearly else None,
        "posted_date": _epoch_date(j.get("pubDate")),
        "employment_type": _norm_type(j.get("employmentType")),
    }


def _from_arbeitnow(j: dict) -> dict:
    types = j.get("job_types") or []
    # Live API sometimes returns a dict/mapping instead of a list — indexing
    # with [0] then raises KeyError and used to abort the whole refresh.
    if isinstance(types, list):
        first_type = types[0] if types else None
    elif isinstance(types, dict):
        first_type = next(iter(types.values()), None) if types else None
    else:
        first_type = types
    return {
        "provider": "arbeitnow",
        "title": j.get("title"),
        "employer": j.get("company_name"),
        "url": j.get("url"),
        # Arbeitnow is Europe-heavy; ``remote`` is an explicit flag and the
        # location is a plain city/country string.
        "location": ("Remote - " if j.get("remote") else "") + (j.get("location") or ""),
        "description": j.get("description") or "",
        "posted_date": _epoch_date(j.get("created_at")),
        "employment_type": _norm_type(first_type),
    }


def _from_remoteok(j: dict) -> dict:
    tags = [str(t).lower() for t in (j.get("tags") or [])]
    return {
        "provider": "remoteok",
        "title": j.get("position"),
        "employer": j.get("company"),
        "url": j.get("url"),
        "location": j.get("location") or "Worldwide",
        "description": j.get("description") or "",
        "salary_min": j.get("salary_min") or None,
        "salary_max": j.get("salary_max") or None,
        "posted_date": _date_prefix(j.get("date")),
        "employment_type": "contract" if "contract" in tags else None,
    }


# --- Small shared helpers ------------------------------------------------------

_TYPE_MAP = {
    "full_time": "full_time", "full-time": "full_time", "full time": "full_time",
    "fulltime": "full_time",
    "part_time": "part_time", "part-time": "part_time", "part time": "part_time",
    "parttime": "part_time",
    "contract": "contract", "contractor": "contract", "freelance": "freelance",
    "internship": "internship", "intern": "internship", "temporary": "temporary",
}


def normalize_employment_type(value) -> str | None:
    """Map a vendor's employment-type spelling onto the contract vocabulary.

    Shared across remote boards AND the ATS extractors (Lever "Full-time",
    Ashby "FullTime", USAJOBS "Full-time" all land on "full_time"). Unknown
    spellings return None rather than inventing a value.
    """
    if not value:
        return None
    return _TYPE_MAP.get(str(value).strip().lower())


_norm_type = normalize_employment_type


def _date_prefix(value) -> str | None:
    if not value:
        return None
    text = str(value)
    return text[:10] if len(text) >= 10 and text[4] == "-" else None


def _epoch_date(value) -> str | None:
    try:
        return datetime.fromtimestamp(int(value), tz=timezone.utc).date().isoformat()
    except (TypeError, ValueError, OSError, OverflowError):
        return None
