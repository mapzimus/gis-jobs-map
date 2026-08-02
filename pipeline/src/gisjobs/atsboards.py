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
    """Job title. Lever calls it ``text``; the others call it ``title``."""
    if vendor == "lever":
        return raw.get("text") or ""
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
    return raw.get("jobUrl") or None


def posting_id(vendor: str, raw: dict) -> str | None:
    """The board's own id for a posting, as a string.

    Greenhouse uses integers, Lever and Ashby use UUIDs — normalize to str so
    callers compare consistently.
    """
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
    # Ashby: current boards return "location"; "locationName" is the older
    # field name and still appears on some tenants. Fall back to the postal
    # address so a posting is never left location-less.
    location = raw.get("locationName") or raw.get("location")
    if location:
        return location
    postal = (raw.get("address") or {}).get("postalAddress") or {}
    parts = [postal.get("addressLocality"), postal.get("addressRegion")]
    return ", ".join(p for p in parts if p)
