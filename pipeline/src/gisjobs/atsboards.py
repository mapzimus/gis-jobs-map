"""Key-free access to public ATS job-board APIs (Greenhouse / Lever / Ashby).

These three vendors publish every open role on a board as **unauthenticated
JSON** — no API key, no scraping, no anti-bot. That makes them the one
discovery surface that works with zero secrets configured, which is why
:mod:`discover` can find real jobs on a bare checkout and in CI.

One fetch per board per process: :func:`fetch_board` is memoized, so
:mod:`discover` (enumerating a board) and :mod:`extract` (pulling one posting
off it) share a single HTTP round trip instead of refetching Esri's 400-plus
postings once per candidate.

Payload shapes differ per vendor, so the ``posting_*`` accessors normalize the
handful of fields discovery needs. :mod:`extract` still owns full field
mapping — this module only gets the raw records to it.
"""

from __future__ import annotations

import logging
from functools import lru_cache

import httpx

from . import config

log = logging.getLogger(__name__)

USER_AGENT = "gis-jobs-atlas/0.1 (+https://github.com/mapzimus/gis-jobs-map)"

_TIMEOUT = 30.0


@lru_cache(maxsize=None)
def fetch_board(vendor: str, slug: str) -> tuple[dict, ...]:
    """Return every raw posting on one board, or ``()`` if unavailable.

    Memoized per (vendor, slug). Returns a tuple so the cached value cannot be
    mutated by a caller. Never raises: a dead board logs a warning and yields
    no postings, so one bad slug cannot abort a refresh.
    """
    if vendor == "bamboo":
        return _fetch_bamboo(slug)
    if vendor == "workday":
        return _fetch_workday(slug)
    template = config.ATS_API_TEMPLATES.get(vendor)
    if not template:
        log.warning("No public API template for ATS vendor %r", vendor)
        return ()

    url = template.format(slug=slug)
    try:
        resp = httpx.get(
            url,
            timeout=_TIMEOUT,
            follow_redirects=True,
            headers={"User-Agent": USER_AGENT},
        )
        resp.raise_for_status()
        payload = resp.json()
    except httpx.HTTPError as exc:
        log.warning("ATS board %s/%s unavailable: %s", vendor, slug, exc)
        return ()
    except ValueError as exc:  # non-JSON body
        log.warning("ATS board %s/%s returned non-JSON: %s", vendor, slug, exc)
        return ()

    return tuple(_postings(vendor, payload))


def _fetch_bamboo(slug: str) -> tuple[dict, ...]:
    """BambooHR public careers list: ``https://{slug}.bamboohr.com/careers/list``.

    Returns ``{"result": [{id, jobOpeningName, location{city,state},
    isRemote, ...}]}`` with no auth. Descriptions live behind a per-posting
    detail endpoint fetched at extraction time.
    """
    url = f"https://{slug}.bamboohr.com/careers/list"
    try:
        resp = httpx.get(
            url, timeout=_TIMEOUT, follow_redirects=True,
            headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
        )
        resp.raise_for_status()
        payload = resp.json()
    except (httpx.HTTPError, ValueError) as exc:
        log.warning("BambooHR board %s unavailable: %s", slug, exc)
        return ()
    result = payload.get("result") if isinstance(payload, dict) else None
    return tuple(r for r in (result or []) if isinstance(r, dict))


# Workday result pages are 20 postings; cap how deep one tenant can go so a
# giant employer cannot eat a whole refresh. Multiple search terms cover
# Max's adjacent lanes — a single "GIS" query misses planner / data-analyst
# roles at MITRE-style employers (docs/search-profile.md).
_WORKDAY_MAX_PER_TERM = 40
_WORKDAY_SEARCH_TERMS = (
    "GIS", "geospatial", "planner", "data analyst", "data scientist",
)


def parse_workday_slug(slug: str) -> tuple[str, str, str] | None:
    """Registry slugs for Workday encode ``tenant:wdhost:site``."""
    parts = slug.split(":")
    return (parts[0], parts[1], parts[2]) if len(parts) == 3 else None


def _fetch_workday(slug: str) -> tuple[dict, ...]:
    """Workday CXS search: undocumented but stable JSON used by every tenant's
    own careers page. A GET to the site first seeds the session cookies some
    tenants require before the POST works.
    """
    parsed = parse_workday_slug(slug)
    if parsed is None:
        log.warning("Workday slug %r is not tenant:wdhost:site", slug)
        return ()
    tenant, wdhost, site = parsed
    base = f"https://{tenant}.{wdhost}.myworkdayjobs.com"
    out: list[dict] = []
    seen_paths: set[str] = set()
    try:
        with httpx.Client(
            timeout=_TIMEOUT, follow_redirects=True,
            headers={"User-Agent": USER_AGENT},
        ) as client:
            client.get(f"{base}/{site}")
            for term in _WORKDAY_SEARCH_TERMS:
                offset = 0
                while offset < _WORKDAY_MAX_PER_TERM:
                    resp = client.post(
                        f"{base}/wday/cxs/{tenant}/{site}/jobs",
                        json={
                            "appliedFacets": {},
                            "limit": 20,
                            "offset": offset,
                            "searchText": term,
                        },
                        headers={"Accept": "application/json"},
                    )
                    resp.raise_for_status()
                    data = resp.json()
                    postings = [
                        p for p in (data.get("jobPostings") or [])
                        if isinstance(p, dict)
                    ]
                    for p in postings:
                        path = p.get("externalPath") or p.get("title") or ""
                        if path in seen_paths:
                            continue
                        seen_paths.add(path)
                        out.append(p)
                    offset += 20
                    if not postings or offset >= int(data.get("total") or 0):
                        break
    except (httpx.HTTPError, ValueError) as exc:
        log.warning("Workday board %s unavailable: %s", slug, exc)
        return tuple(out)
    return tuple(out)


def _postings(vendor: str, payload) -> list[dict]:
    """Pull the list of postings out of a vendor's envelope."""
    if vendor == "lever":
        # Lever returns a bare array.
        return [p for p in payload if isinstance(p, dict)] if isinstance(payload, list) else []
    # Greenhouse and Ashby both wrap in {"jobs": [...]}.
    if isinstance(payload, dict):
        jobs = payload.get("jobs")
        if isinstance(jobs, list):
            return [j for j in jobs if isinstance(j, dict)]
    return []


# --- Field accessors (normalize the three payload shapes) --------------------

def posting_title(vendor: str, raw: dict) -> str:
    """Job title. Lever calls it ``text``; BambooHR ``jobOpeningName``."""
    if vendor == "lever":
        return raw.get("text") or ""
    if vendor == "bamboo":
        return raw.get("jobOpeningName") or ""
    return raw.get("title") or ""


def posting_description(vendor: str, raw: dict) -> str:
    """Raw (possibly HTML) description text, for relevance matching only."""
    if vendor == "greenhouse":
        return raw.get("content") or ""
    if vendor == "lever":
        return raw.get("descriptionPlain") or raw.get("description") or ""
    return raw.get("descriptionHtml") or raw.get("descriptionPlain") or ""


def posting_url(vendor: str, slug: str, raw: dict) -> str | None:
    """The canonical public URL of this posting on the employer's board."""
    if vendor == "greenhouse":
        absolute = raw.get("absolute_url")
        if absolute:
            return absolute
        job_id = raw.get("id")
        return f"https://boards.greenhouse.io/{slug}/jobs/{job_id}" if job_id else None
    if vendor == "lever":
        return raw.get("hostedUrl") or None
    if vendor == "bamboo":
        job_id = raw.get("id")
        return f"https://{slug}.bamboohr.com/careers/{job_id}" if job_id else None
    if vendor == "workday":
        parsed = parse_workday_slug(slug)
        path = raw.get("externalPath")
        if not parsed or not path:
            return None
        tenant, wdhost, site = parsed
        return f"https://{tenant}.{wdhost}.myworkdayjobs.com/en-US/{site}{path}"
    return raw.get("jobUrl") or None


def posting_id(vendor: str, raw: dict) -> str | None:
    """The board's own id for a posting, as a string.

    Greenhouse uses integers, Lever and Ashby use UUIDs, Workday's stable
    handle is the posting's ``externalPath`` — normalize to str so callers
    compare consistently.
    """
    if vendor == "workday":
        value = raw.get("externalPath")
        return str(value) if value else None
    value = raw.get("id")
    return str(value) if value is not None else None


def board_employer(vendor: str, slug: str) -> str:
    """Human-readable employer name for a board slug.

    Board slugs are machine identifiers ("planetlabs", "hawkeye360"); the
    registry carries the name a person would recognize. Unregistered slugs
    fall back to a title-cased guess rather than surfacing raw lowercase.
    """
    for board_vendor, board_slug, employer in config.ATS_BOARDS:
        if board_vendor == vendor and board_slug == slug:
            return employer
    return slug.replace("-", " ").replace("_", " ").title()


def posting_location(vendor: str, raw: dict) -> str:
    """Free-text location, used by discovery for an early scope hint."""
    if vendor == "greenhouse":
        offices = raw.get("offices") or []
        if offices and isinstance(offices[0], dict):
            return offices[0].get("name") or ""
        location = raw.get("location")
        if isinstance(location, dict):
            return location.get("name") or ""
        return ""
    if vendor == "lever":
        return (raw.get("categories") or {}).get("location") or ""
    if vendor == "bamboo":
        if raw.get("isRemote"):
            return "Remote"
        loc = raw.get("location") or {}
        parts = [loc.get("city"), loc.get("state")]
        return ", ".join(p for p in parts if p)
    if vendor == "workday":
        return raw.get("locationsText") or ""
    # Ashby: current boards return "location"; "locationName" is the older
    # field name and still appears on some tenants. Fall back to the postal
    # address so a posting is never left location-less.
    location = raw.get("locationName") or raw.get("location")
    if location:
        return location
    postal = (raw.get("address") or {}).get("postalAddress") or {}
    parts = [postal.get("addressLocality"), postal.get("addressRegion")]
    return ", ".join(p for p in parts if p)
