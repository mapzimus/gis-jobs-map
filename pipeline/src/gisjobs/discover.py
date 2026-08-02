"""Discovery: build candidate jobs from multiple surfaces.

Sources (PLAN.md -> "Canonical-source strategy", step 1):
  1. USAJOBS public API  — New England locations + geospatial series.
  2. Firecrawl search    — New England + remote (US + international) keywords.

Both sources are optional: if a key is missing the source is silently skipped
rather than crashing. Candidates are URL-deduped before returning (resolve.py
will do a deeper canonical dedupe later).
"""

from __future__ import annotations

import logging

import httpx

from . import config
from .models import Candidate, SourceType

log = logging.getLogger(__name__)

try:
    from firecrawl import FirecrawlApp
except ImportError:  # pragma: no cover
    FirecrawlApp = None  # type: ignore[assignment,misc]

_USAJOBS_ENDPOINT = "https://data.usajobs.gov/api/search"
_USAJOBS_RESULTS_PER_PAGE = 25


def discover(limit: int = 50) -> list[Candidate]:
    """Return up to ``limit`` candidate postings from all enabled sources."""
    if not config.USAJOBS_API_KEY and not config.FIRECRAWL_API_KEY:
        log.warning("No API keys configured — discovery returning empty list.")
        return []

    candidates: list[Candidate] = []
    seen_urls: set[str] = set()

    def add(cands: list[Candidate]) -> None:
        for c in cands:
            key = c.source_url.rstrip("/").split("?")[0]
            if key not in seen_urls:
                seen_urls.add(key)
                candidates.append(c)

    # 1. USAJOBS — series × New England locations --------------------------------
    if config.USAJOBS_API_KEY:
        add(_discover_usajobs(limit - len(candidates)))

    # 2. Firecrawl — New England + remote US -------------------------------------
    if config.FIRECRAWL_API_KEY and FirecrawlApp is not None and len(candidates) < limit:
        add(_discover_firecrawl(
            config.SEARCH_QUERIES,
            country="us",
            remaining=limit - len(candidates),
        ))

    # 3. Firecrawl — international remote (no US country bias) -------------------
    if config.FIRECRAWL_API_KEY and FirecrawlApp is not None and len(candidates) < limit:
        add(_discover_firecrawl(
            config.REMOTE_INTL_QUERIES,
            country=None,
            remaining=limit - len(candidates),
        ))

    return candidates[:limit]


def _discover_usajobs(remaining: int) -> list[Candidate]:
    """Query USAJOBS by occupational series, preferring New England locations."""
    out: list[Candidate] = []
    if remaining <= 0:
        return out

    # First: series + location filters for New England.
    for series in config.USAJOBS_SERIES:
        for location in config.USAJOBS_LOCATIONS:
            if len(out) >= remaining:
                return out
            batch = _usajobs_search(
                {"JobCategoryCode": series, "LocationName": location}
            )
            out.extend(batch)

    # Second: keyword sweeps without location (catch telework / remote federal).
    keywords = ["GIS", "geospatial", "cartograph", "remote sensing", "geodesy"]
    for kw in keywords:
        if len(out) >= remaining:
            break
        out.extend(_usajobs_search({"Keyword": kw, "PositionScheduleTypeCode": "2"}))
        # Schedule type 2 = part-time often; also try telework filter via keyword.
        out.extend(_usajobs_search({"Keyword": f"{kw} telework"}))

    # Dedupe within this source before returning.
    seen: set[str] = set()
    deduped: list[Candidate] = []
    for c in out:
        key = c.source_url.rstrip("/").split("?")[0]
        if key not in seen:
            seen.add(key)
            deduped.append(c)
    return deduped[:remaining]


def _usajobs_search(extra_params: dict) -> list[Candidate]:
    params = {
        "ResultsPerPage": _USAJOBS_RESULTS_PER_PAGE,
        "WhoMayApply": "public",
        **extra_params,
    }
    try:
        resp = httpx.get(
            _USAJOBS_ENDPOINT,
            params=params,
            headers={
                "Authorization-Key": config.USAJOBS_API_KEY,
                "User-Agent": config.USAJOBS_EMAIL,
                "Host": "data.usajobs.gov",
            },
            timeout=15,
        )
        resp.raise_for_status()
        return _candidates_from_usajobs(resp.json())
    except httpx.HTTPError as exc:
        log.warning("USAJOBS search %s failed: %s", extra_params, exc)
        return []


def _discover_firecrawl(
    queries: list[str],
    *,
    country: str | None,
    remaining: int,
) -> list[Candidate]:
    if remaining <= 0 or FirecrawlApp is None:
        return []
    fc = FirecrawlApp(api_key=config.FIRECRAWL_API_KEY)
    out: list[Candidate] = []
    for query in queries:
        if len(out) >= remaining:
            break
        try:
            params: dict = {"limit": 10, "lang": "en"}
            if country:
                params["country"] = country
            result = fc.search(f"{query} jobs", params=params)
            raw = result.data if hasattr(result, "data") else (result or [])
            out.extend(_candidates_from_firecrawl_results(
                [
                    {
                        "url": getattr(r, "url", None) or (r.get("url") if isinstance(r, dict) else None),
                        "title": (
                            (getattr(r, "metadata", None) or {}).get("title")
                            or (r.get("metadata", {}).get("title") if isinstance(r, dict) else None)
                        ),
                        "description": (
                            (getattr(r, "metadata", None) or {}).get("description")
                            or (r.get("metadata", {}).get("description") if isinstance(r, dict) else None)
                        ),
                    }
                    for r in raw
                ]
            ))
        except Exception as exc:  # noqa: BLE001 — Firecrawl SDK raises generic exceptions
            log.warning("Firecrawl search for %r failed: %s", query, exc)
    return out[:remaining]


def _candidates_from_usajobs(data: dict) -> list[Candidate]:
    """Parse a USAJOBS /api/search JSON response into Candidates."""
    try:
        items = data["SearchResult"]["SearchResultItems"]
    except (KeyError, TypeError):
        return []
    out = []
    for item in items:
        try:
            desc = item["MatchedObjectDescriptor"]
            url = desc.get("PositionURI") or desc.get("ApplyURI", [None])[0]
            if not url:
                continue
            out.append(
                Candidate(
                    source_url=url,
                    source_type=SourceType.GOV,
                    raw_title=desc.get("PositionTitle"),
                    raw_snippet=desc.get("OrganizationName"),
                )
            )
        except (KeyError, IndexError, TypeError):
            continue
    return out


def _candidates_from_firecrawl_results(results: list[dict]) -> list[Candidate]:
    """Convert Firecrawl search result dicts into Candidates."""
    out = []
    for r in results:
        url = r.get("url")
        if not url:
            continue
        out.append(
            Candidate(
                source_url=url,
                source_type=SourceType.AGGREGATOR,
                raw_title=r.get("title"),
                raw_snippet=r.get("description"),
            )
        )
    return out
