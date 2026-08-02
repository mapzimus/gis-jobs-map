"""Discovery: build candidate jobs from multiple surfaces.

Sources (PLAN.md -> "Canonical-source strategy", step 1):
  1. ATS job boards      — Greenhouse / Lever / Ashby public JSON. **No key.**
  2. USAJOBS public API  — New England locations + geospatial series.
  3. Firecrawl search    — New England + remote (US + international) keywords.

Source 1 needs no credentials, so discovery yields real jobs on a bare
checkout and in CI. Sources 2 and 3 are additive: a missing key skips that
source rather than crashing. Candidates are URL-deduped before returning
(resolve.py does the deeper canonical dedupe later).

ATS discovery inverts the usual flow. Instead of searching the open web and
tracing hits *back* to a canonical source, it starts **at** the canonical
source — an employer's own board — so every candidate is verified by
construction. The cost is coverage: we only see employers in the registry
(``config.ATS_BOARDS``), which is why the keyed sources still matter.
"""

from __future__ import annotations

import logging
from concurrent.futures import ThreadPoolExecutor

import httpx

from . import atsboards, config
from .classify import is_geospatial
from .geocode import normalize_location
from .models import Candidate, SourceType

log = logging.getLogger(__name__)

# Boards are independent HTTP calls; a little concurrency keeps a refresh
# brisk without hammering any single vendor.
_BOARD_WORKERS = 6

try:
    from firecrawl import FirecrawlApp
except ImportError:  # pragma: no cover
    FirecrawlApp = None  # type: ignore[assignment,misc]

_USAJOBS_ENDPOINT = "https://data.usajobs.gov/api/search"
_USAJOBS_RESULTS_PER_PAGE = 25


def discover(limit: int = 50, scope: bool = True) -> list[Candidate]:
    """Return up to ``limit`` candidate postings from all enabled sources.

    ``scope`` mirrors the pipeline's New England + remote filter. When True,
    ATS discovery skips postings it can already tell are out of scope, so the
    ``limit`` budget is spent on jobs that will survive to export.
    """
    candidates: list[Candidate] = []
    seen_urls: set[str] = set()

    def add(cands: list[Candidate]) -> None:
        for c in cands:
            key = c.source_url.rstrip("/").split("?")[0]
            if key not in seen_urls:
                seen_urls.add(key)
                candidates.append(c)

    # 0. ATS boards — no key required, always runs -------------------------------
    # With no keys, ATS gets the whole budget (it's the only source). With keys,
    # it takes half, leaving room for USAJOBS/Firecrawl to contribute employers
    # the registry doesn't cover.
    has_keyed_sources = bool(config.USAJOBS_API_KEY or config.FIRECRAWL_API_KEY)
    ats_budget = max(1, limit // 2) if has_keyed_sources else limit
    add(_discover_ats(ats_budget, scope=scope))

    if not has_keyed_sources:
        log.info(
            "No USAJOBS/Firecrawl keys — ATS boards only (%d candidates).",
            len(candidates),
        )
        return candidates[:limit]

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


def _discover_ats(remaining: int, *, scope: bool = True) -> list[Candidate]:
    """Enumerate the registry's public ATS boards for geospatial postings.

    Boards are fetched concurrently, then **interleaved** round-robin so the
    budget is spread across employers. Esri alone posts hundreds of geospatial
    roles; taking boards in order would spend the whole limit before reaching
    the smaller employers.
    """
    if remaining <= 0 or not config.ATS_BOARDS:
        return []

    with ThreadPoolExecutor(max_workers=_BOARD_WORKERS) as pool:
        per_board = list(pool.map(
            lambda board: _candidates_from_board(*board, scope=scope),
            config.ATS_BOARDS,
        ))

    found = sum(len(b) for b in per_board)
    dead = [f"{v}/{s}" for (v, s, _), b in zip(config.ATS_BOARDS, per_board) if not b]
    log.info("ATS discovery: %d geospatial postings across %d boards",
             found, len(per_board) - len(dead))
    if dead:
        log.info("ATS boards with no geospatial hits: %s", ", ".join(dead))

    interleaved = _interleave(per_board)
    if found > remaining:
        log.info("ATS discovery: capping %d candidates at limit %d", found, remaining)
    return interleaved[:remaining]


def _candidates_from_board(
    vendor: str, slug: str, employer: str, *, scope: bool = True
) -> list[Candidate]:
    """Fetch one board and keep the geospatial, in-scope postings."""
    out: list[Candidate] = []
    for raw in atsboards.fetch_board(vendor, slug):
        title = atsboards.posting_title(vendor, raw)
        description = atsboards.posting_description(vendor, raw)
        # strict: on a company board the title must carry the signal — see
        # is_geospatial. Company boilerplate makes descriptions useless here.
        if not is_geospatial(title, description, strict=True):
            continue
        url = atsboards.posting_url(vendor, slug, raw)
        if not url:
            continue
        if scope and not _location_may_be_in_scope(
            atsboards.posting_location(vendor, raw)
        ):
            continue
        out.append(Candidate(
            source_url=url,
            source_type=SourceType.ATS,
            ats_vendor=vendor,
            ats_slug=slug,
            ats_posting_id=atsboards.posting_id(vendor, raw),
            canonical_url=url,
            raw_title=title,
            raw_snippet=employer,
        ))
    return out


def _location_may_be_in_scope(text: str) -> bool:
    """Lenient pre-filter: drop only postings we're *sure* are out of scope.

    Discovery sees a short location string, not the full posting, so it errs
    toward keeping. An unparseable or empty location passes through and is
    judged later by :mod:`scope` on properly extracted fields — only a
    confidently-identified non-New-England state is dropped here.
    """
    loc = normalize_location(text or "")
    if loc["remote"]:
        return True
    state = loc["state"]
    if state is None:
        return True
    return state in config.NEW_ENGLAND_STATES


def _interleave(groups: list[list[Candidate]]) -> list[Candidate]:
    """Round-robin flatten so no single board dominates the result."""
    out: list[Candidate] = []
    for i in range(max((len(g) for g in groups), default=0)):
        for group in groups:
            if i < len(group):
                out.append(group[i])
    return out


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
