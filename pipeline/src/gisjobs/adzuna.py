"""Adzuna job-search API — the New England discovery surface.

Why this exists: New England's GIS employers are municipalities, state
agencies, water/utility authorities and engineering consultancies (City of
Worcester, MWRA, Eversource, Wood, Woodard & Curran). None of them publish a
Greenhouse/Lever/Ashby board. They post on NeoGov, iCIMS, ADP and in-house
systems — no free public API between them, and NeoGov's terms forbid automated
access. Probing 57 New England employer boards across every vendor this
pipeline speaks found **three** live, with one geospatial role among them.

That is the ceiling of board enumeration, and no amount of registry expansion
lifts it. Aggregators exist precisely because they have already integrated
those fragmented systems, so this module buys that coverage through a
documented API instead of scraping anyone.

Canonical sourcing still holds. Adzuna hands back a redirect link, so
:func:`resolve_canonical` follows it to the employer's own posting and the
usual ATS detection takes over from there — an Adzuna hit that lands on a
Greenhouse board is indistinguishable from one discovered on that board.

Needs a free key: https://developer.adzuna.com/ (app_id + app_key). Without
one this module is skipped, exactly like Firecrawl and USAJOBS.
"""

from __future__ import annotations

import logging
from concurrent.futures import ThreadPoolExecutor

import httpx

from . import config

log = logging.getLogger(__name__)

_ENDPOINT = "https://api.adzuna.com/v1/api/jobs/{country}/search/1"
_TIMEOUT = 25.0
_USER_AGENT = "gis-jobs-atlas/0.1 (+https://github.com/mapzimus/gis-jobs-map)"


def enabled() -> bool:
    """True when both halves of the Adzuna credential are present."""
    return bool(config.ADZUNA_APP_ID and config.ADZUNA_APP_KEY)


def search(what: str, where: str, *, distance_km: int, per_page: int = 50) -> list[dict]:
    """One Adzuna query. Returns raw result dicts, or ``[]`` on any failure.

    Never raises: a dead query logs and yields nothing rather than aborting a
    refresh, matching how every other source here degrades.
    """
    if not enabled():
        return []
    params = {
        "app_id": config.ADZUNA_APP_ID,
        "app_key": config.ADZUNA_APP_KEY,
        "what": what,
        "where": where,
        "distance": distance_km,
        "results_per_page": per_page,
        "max_days_old": config.ADZUNA_MAX_DAYS_OLD,
        "content-type": "application/json",
    }
    url = _ENDPOINT.format(country=config.ADZUNA_COUNTRY)
    try:
        resp = httpx.get(url, params=params, timeout=_TIMEOUT,
                         headers={"User-Agent": _USER_AGENT})
        resp.raise_for_status()
        payload = resp.json()
    except httpx.HTTPError as exc:
        log.warning("Adzuna query %r/%r failed: %s", what, where, exc)
        return []
    except ValueError as exc:
        log.warning("Adzuna returned non-JSON for %r/%r: %s", what, where, exc)
        return []

    results = payload.get("results")
    return [r for r in results if isinstance(r, dict)] if isinstance(results, list) else []


# --- Field accessors ----------------------------------------------------------

def title(raw: dict) -> str:
    return raw.get("title") or ""


def employer(raw: dict) -> str:
    return (raw.get("company") or {}).get("display_name") or ""


def description(raw: dict) -> str:
    return raw.get("description") or ""


def url(raw: dict) -> str | None:
    return raw.get("redirect_url") or None


def location_text(raw: dict) -> str:
    """Best free-text location for this posting.

    ``area`` is an outside-in hierarchy — ``["US", "Massachusetts", "Suffolk
    County", "Boston"]`` — which pins the state far more reliably than
    ``display_name`` ("Boston, Suffolk County" names no state at all). Prefer
    "City, State" built from it.
    """
    loc = raw.get("location") or {}
    area = loc.get("area")
    if isinstance(area, list) and len(area) >= 2:
        state = area[1]
        city = area[-1] if len(area) >= 3 else None
        return f"{city}, {state}" if city and city != state else str(state)
    return loc.get("display_name") or ""


def salary(raw: dict) -> tuple[int | None, int | None]:
    def _int(value):
        try:
            return int(float(value))
        except (TypeError, ValueError):
            return None
    return _int(raw.get("salary_min")), _int(raw.get("salary_max"))


def posted_date(raw: dict) -> str | None:
    created = raw.get("created")
    return created[:10] if isinstance(created, str) and len(created) >= 10 else None


def contract_type(raw: dict) -> str | None:
    return raw.get("contract_type") or None


# --- Canonical resolution -----------------------------------------------------

def resolve_canonical(redirect_url: str) -> str | None:
    """Follow an Adzuna redirect to the employer's own posting.

    The whole point of this project is linking to the real source rather than
    an aggregator, and the redirect is what makes that possible: once resolved,
    a hit that lands on a Greenhouse board is detected as one by the normal
    ATS logic. Returns ``None`` when the redirect can't be followed, leaving
    the posting honestly marked as aggregator-only.
    """
    try:
        resp = httpx.get(
            redirect_url,
            timeout=_TIMEOUT,
            follow_redirects=True,
            headers={"User-Agent": _USER_AGENT},
        )
    except httpx.HTTPError as exc:
        log.debug("Adzuna redirect %s unresolved: %s", redirect_url, exc)
        return None

    final = str(resp.url)
    # A redirect that never left Adzuna resolved to nothing useful.
    if "adzuna." in httpx.URL(final).host:
        return None
    return final


def resolve_many(urls: list[str], *, max_workers: int = 8) -> dict[str, str | None]:
    """Resolve redirects concurrently. Maps input url -> final url or None."""
    if not urls:
        return {}
    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        finals = list(pool.map(resolve_canonical, urls))
    return dict(zip(urls, finals))
