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


def credential_gap() -> str | None:
    """Human reason Adzuna is disabled, or ``None`` when both halves are set.

    Distinguishes the common failure mode — ``ADZUNA_APP_ID`` set in Actions
    but ``ADZUNA_APP_KEY`` left blank — from "nothing configured at all".
    """
    has_id = bool(config.ADZUNA_APP_ID)
    has_key = bool(config.ADZUNA_APP_KEY)
    if has_id and has_key:
        return None
    if has_id and not has_key:
        return (
            "ADZUNA_APP_ID is set but the app key is missing. Easiest fix: "
            "edit the existing ADZUNA_APP_ID Actions secret to "
            "`your_app_id:your_app_key` (one secret, colon-separated). "
            "Or add ADZUNA_APP_KEY. Free pair: https://developer.adzuna.com/"
        )
    if has_key and not has_id:
        return (
            "ADZUNA_APP_KEY is set but ADZUNA_APP_ID is blank — Adzuna needs "
            "BOTH. Add the app id secret, then re-run Refresh."
        )
    return (
        "Adzuna credentials not set (ADZUNA_APP_ID / ADZUNA_APP_KEY). "
        "Those are the jobs you see on Google/Indeed/LinkedIn for Boston "
        "towns and consultancies. Free key: https://developer.adzuna.com/"
    )


# Set once a credential rejection is reported, so a refresh complains loudly
# exactly once rather than twenty identical times.
_credentials_rejected = False


def credentials_rejected() -> bool:
    """True if Adzuna refused this run's credentials."""
    return _credentials_rejected


def reset_credential_state() -> None:
    """Clear the rejection latch (used by tests and between runs)."""
    global _credentials_rejected
    _credentials_rejected = False


def _report_bad_credentials(status: int) -> None:
    global _credentials_rejected
    if _credentials_rejected:
        return
    _credentials_rejected = True
    log.error(
        "Adzuna rejected the credentials (HTTP %s). ADZUNA_APP_ID / "
        "ADZUNA_APP_KEY are set but wrong — check for a typo or swapped "
        "pair at https://developer.adzuna.com/. New England coverage comes "
        "from this source, so it will look empty until this is fixed.",
        status,
    )


def preflight() -> tuple[bool, str]:
    """Cheap credential check: are these keys actually accepted?

    Returns ``(ok, human_message)``. Used by ``gisjobs doctor`` so a typo is
    diagnosable in one command instead of inferred from an empty result set.
    """
    if not enabled():
        return False, credential_gap() or (
            "Adzuna: no credentials set (ADZUNA_APP_ID / ADZUNA_APP_KEY). "
            "Free key: https://developer.adzuna.com/"
        )
    try:
        resp = httpx.get(
            _ENDPOINT.format(country=config.ADZUNA_COUNTRY),
            params={
                "app_id": config.ADZUNA_APP_ID,
                "app_key": config.ADZUNA_APP_KEY,
                "what": "GIS",
                "where": "Boston, MA",
                "results_per_page": 1,
            },
            timeout=_TIMEOUT,
            headers={"User-Agent": _USER_AGENT},
        )
    except httpx.HTTPError as exc:
        return False, f"Adzuna: could not reach the API ({exc})"

    if resp.status_code in (401, 403):
        return False, (
            f"Adzuna: credentials REJECTED (HTTP {resp.status_code}). The keys "
            "are set but wrong — likely a typo, or app_id and app_key swapped."
        )
    if resp.status_code != 200:
        return False, f"Adzuna: unexpected HTTP {resp.status_code}"
    try:
        count = resp.json().get("count")
    except ValueError:
        return False, "Adzuna: got a non-JSON response"
    return True, f"Adzuna: credentials OK ({count} GIS jobs near Boston)"


def search(
    what: str,
    where: str,
    *,
    distance_km: int,
    per_page: int = 50,
    country: str | None = None,
) -> list[dict]:
    """One Adzuna query. Returns raw result dicts, or ``[]`` on any failure.

    Never raises: a dead query logs and yields nothing rather than aborting a
    refresh, matching how every other source here degrades.

    ``country`` defaults to ``config.ADZUNA_COUNTRY`` (``us``). Pass ``gb``,
    ``ca``, ``de``, … for international endpoints.
    """
    if not enabled():
        return []
    params = {
        "app_id": config.ADZUNA_APP_ID,
        "app_key": config.ADZUNA_APP_KEY,
        "what": what,
        "where": where,
        "results_per_page": per_page,
        "max_days_old": config.ADZUNA_MAX_DAYS_OLD,
        "content-type": "application/json",
    }
    if distance_km and where:
        params["distance"] = distance_km
    url = _ENDPOINT.format(country=(country or config.ADZUNA_COUNTRY).lower())
    try:
        resp = httpx.get(url, params=params, timeout=_TIMEOUT,
                         headers={"User-Agent": _USER_AGENT})
        # A mistyped credential fails EVERY query identically, which otherwise
        # reads as "New England just has no jobs" — the exact wrong conclusion.
        # Say so once, loudly, instead of burying 20 identical warnings.
        if resp.status_code in (401, 403):
            _report_bad_credentials(resp.status_code)
            return []
        resp.raise_for_status()
        payload = resp.json()
    except httpx.HTTPError as exc:
        log.warning("Adzuna query %r/%r (%s) failed: %s",
                    what, where, country or config.ADZUNA_COUNTRY, exc)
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
