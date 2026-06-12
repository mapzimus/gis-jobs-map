"""Discovery: build candidate jobs from multiple surfaces.

Sources (PLAN.md -> "Canonical-source strategy", step 1):
  1. USAJOBS public API  — clean gov data, no scraping needed.
  2. Firecrawl search    — keyword searches across the open web.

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

# Firecrawl is an optional dependency — only import when a key is present.
try:
    from firecrawl import FirecrawlApp
except ImportError:  # pragma: no cover
    FirecrawlApp = None  # type: ignore[assignment,misc]

# Rate-limiting: USAJOBS allows 500 requests/day.  One request per keyword
# is conservative; we can widen later.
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

    # 1. USAJOBS ---------------------------------------------------------------
    if config.USAJOBS_API_KEY:
        for series in config.USAJOBS_SERIES:
            if len(candidates) >= limit:
                break
            try:
                resp = httpx.get(
                    _USAJOBS_ENDPOINT,
                    params={
                        "JobCategoryCode": series,
                        "ResultsPerPage": _USAJOBS_RESULTS_PER_PAGE,
                        "WhoMayApply": "public",
                    },
                    headers={
                        "Authorization-Key": config.USAJOBS_API_KEY,
                        "User-Agent": config.USAJOBS_EMAIL,
                        "Host": "data.usajobs.gov",
                    },
                    timeout=15,
                )
                resp.raise_for_status()
                add(_candidates_from_usajobs(resp.json()))
            except httpx.HTTPError as exc:
                log.warning("USAJOBS series %s failed: %s", series, exc)

    # 2. Firecrawl search ------------------------------------------------------
    if config.FIRECRAWL_API_KEY and FirecrawlApp is not None:
        fc = FirecrawlApp(api_key=config.FIRECRAWL_API_KEY)
        for query in config.SEARCH_QUERIES:
            if len(candidates) >= limit:
                break
            try:
                result = fc.search(
                    f"{query} jobs",
                    params={"limit": 10, "lang": "en", "country": "us"},
                )
                raw = result.data if hasattr(result, "data") else (result or [])
                add(_candidates_from_firecrawl_results(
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

    return candidates[:limit]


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
