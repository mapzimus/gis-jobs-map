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
import time
from concurrent.futures import ThreadPoolExecutor

import httpx

from . import (
    adzuna,
    apifyjobs,
    atsboards,
    config,
    freeapis,
    nicheboards,
    ravensroles,
    remoteboards,
)
from .classify import is_relevant, data_title_lacks_geo
from .geocode import normalize_location
from .models import Candidate, SourceType
from .config import AGGREGATOR_HOSTS, GIS_BOARD_HOSTS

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

    # Key-free sources (ATS, remote boards, niche HTML boards, Raven's Roles,
    # The Muse) always run; USAJOBS / Adzuna / Firecrawl / keyed free APIs join
    # when keys are present. Independent HTTP surfaces fetch CONCURRENTLY —
    # wall-clock cost is the slowest source, not the sum. Budgets overlap on
    # purpose (ordered add() dedupes; final slice enforces ``limit``); they
    # only bound overfetch.
    has_keyed_sources = bool(
        config.USAJOBS_API_KEY
        or config.FIRECRAWL_API_KEY
        or adzuna.enabled()
        or config.JSEARCH_API_KEY
        or config.JOOBLE_API_KEY
        or config.FINDWORK_API_KEY
        or (config.CAREERONESTOP_USER_ID and config.CAREERONESTOP_API_KEY)
        or apifyjobs.enabled()
    )
    ats_budget = max(1, limit // 2) if has_keyed_sources else max(1, (2 * limit) // 3)
    # Remote boards are key-free and high-yield for the data-analytics lane.
    boards_budget = max(40, limit // 2)
    niche_budget = max(20, limit // 5)
    # Raven's Roles is one JSON dump (~1k rows); NE/remote gate keeps it small.
    ravens_budget = max(40, limit // 3)
    apify_budget = max(40, limit // 2) if apifyjobs.enabled() else 0
    freeapi_budget = max(80, limit)  # Jooble alone can return 500+; don't starve it
    usajobs_budget = max(25, limit // 2) if config.USAJOBS_API_KEY else 0
    # Adzuna reaches New England municipal / state / consultancy employers
    # that public ATS boards miss — give it a real share, not leftovers.
    adzuna_budget = max(20, limit // 2) if adzuna.enabled() else 0

    with ThreadPoolExecutor(max_workers=8) as pool:
        fut_ats = pool.submit(_discover_ats, ats_budget, scope=scope)
        fut_boards = pool.submit(remoteboards.discover_remote_boards, boards_budget)
        fut_niche = pool.submit(nicheboards.discover_niche_boards, niche_budget)
        fut_ravens = pool.submit(ravensroles.discover_ravens_roles, ravens_budget)
        fut_apify = (
            pool.submit(apifyjobs.discover_apify_jobs, apify_budget)
            if apify_budget
            else None
        )
        fut_free = pool.submit(freeapis.discover_free_apis, freeapi_budget)
        fut_usajobs = (
            pool.submit(_discover_usajobs, usajobs_budget) if usajobs_budget else None
        )
        fut_adzuna = (
            pool.submit(_discover_adzuna, adzuna_budget) if adzuna_budget else None
        )

    # Priority: verified ATS → curated remote → niche local boards →
    # Raven's Roles → Apify Indeed/LinkedIn → free APIs → Adzuna →
    # Firecrawl site: (skip Indeed/LinkedIn when Apify covers them) →
    # USAJOBS → open-web Firecrawl.
    add(fut_ats.result())
    add(fut_boards.result())
    add(fut_niche.result())
    add(fut_ravens.result())
    if fut_apify is not None:
        add(fut_apify.result())
    add(fut_free.result())
    if fut_adzuna is not None:
        add(fut_adzuna.result())

    # Site-scoped Indeed / LinkedIn / NeoGov ALWAYS get a reserved slice —
    # previously they only ran when ``len(candidates) < limit``, and ATS +
    # USAJOBS + Adzuna routinely filled the bucket first (0 Indeed hits).
    # When Apify Indeed/LinkedIn is configured, skip those Firecrawl site:
    # queries — Apify already covers them without burning Firecrawl credits.
    if config.FIRECRAWL_API_KEY and FirecrawlApp is not None:
        floor = config.FIRECRAWL_SITE_CANDIDATE_FLOOR
        reserve = config.FIRECRAWL_SITE_CANDIDATE_RESERVE
        if len(candidates) > max(0, limit - floor):
            keep = max(0, limit - floor)
            candidates[:] = candidates[:keep]
            seen_urls.clear()
            for c in candidates:
                seen_urls.add(c.source_url.rstrip("/").split("?")[0])
        site_remaining = min(reserve, max(0, limit - len(candidates)))
        if site_remaining > 0:
            site_queries = list(
                config.SITE_SCOPED_QUERIES[: config.FIRECRAWL_MAX_SITE_QUERIES]
            )
            if apifyjobs.enabled():
                site_queries = [
                    q for q in site_queries
                    if "site:indeed.com" not in q and "site:linkedin.com" not in q
                ]
            if site_queries:
                add(_discover_firecrawl(
                    site_queries,
                    country="us",
                    remaining=site_remaining,
                ))

    if fut_usajobs is not None:
        add(fut_usajobs.result())

    if not (config.USAJOBS_API_KEY or config.FIRECRAWL_API_KEY or apifyjobs.enabled()):
        extras = []
        if niche_budget:
            extras.append("niche")
        if ravens_budget:
            extras.append("Raven's Roles")
        if adzuna_budget:
            extras.append("Adzuna")
        extra_note = f" + {' + '.join(extras)}" if extras else ""
        log.info(
            "No USAJOBS/Firecrawl/Apify keys — ATS + remote boards%s only (%d candidates).",
            extra_note,
            len(candidates),
        )
        return candidates[:limit]

    if config.FIRECRAWL_API_KEY and FirecrawlApp is not None and len(candidates) < limit:
        add(_discover_firecrawl(
            config.SEARCH_QUERIES[: config.FIRECRAWL_MAX_QUERIES],
            country="us",
            remaining=limit - len(candidates),
        ))

    if config.FIRECRAWL_API_KEY and FirecrawlApp is not None and len(candidates) < limit:
        add(_discover_firecrawl(
            config.REMOTE_INTL_QUERIES[: config.FIRECRAWL_MAX_INTL_QUERIES],
            country=None,
            remaining=limit - len(candidates),
        ))

    return candidates[:limit]


def _discover_adzuna(remaining: int) -> list[Candidate]:
    """Search Adzuna across New England anchors + intl remote countries.

    Two steps for US hits: search, then follow each redirect to the employer's
    own posting so the normal ATS detection in :mod:`resolve` can classify it.

    International country endpoints run remote-keyword queries only; on-site
    abroad is out of scope, so those rows are dropped before they spend budget.
    """
    if remaining <= 0 or not adzuna.enabled():
        return []

    seen: set[str] = set()
    raws: list[dict] = []

    # --- US / New England ----------------------------------------------------
    for what, where, distance in config.ADZUNA_QUERIES[: config.ADZUNA_MAX_QUERIES]:
        if len(raws) >= remaining:
            break
        for raw in adzuna.search(
            what, where,
            distance_km=distance,
            per_page=config.ADZUNA_RESULTS_PER_PAGE,
            country="us",
        ):
            link = adzuna.url(raw)
            if not link or link in seen:
                continue
            if not is_relevant(adzuna.title(raw), adzuna.description(raw)):
                continue
            if data_title_lacks_geo(adzuna.title(raw), adzuna.description(raw)):
                continue
            seen.add(link)
            raws.append(raw)

    # --- International remote ------------------------------------------------
    intl_budget = max(0, remaining - len(raws))
    intl_hits = 0
    if intl_budget > 0:
        queries = config.ADZUNA_INTL_QUERIES[: config.ADZUNA_INTL_MAX_QUERIES]
        for country in config.ADZUNA_INTL_COUNTRIES:
            if intl_hits >= intl_budget:
                break
            per_country = 0
            for what in queries:
                if intl_hits >= intl_budget or per_country >= config.ADZUNA_INTL_MAX_PER_COUNTRY:
                    break
                for raw in adzuna.search(
                    what, "",
                    distance_km=0,
                    per_page=min(25, config.ADZUNA_RESULTS_PER_PAGE),
                    country=country,
                ):
                    link = adzuna.url(raw)
                    if not link or link in seen:
                        continue
                    title = adzuna.title(raw)
                    desc = adzuna.description(raw)
                    loc = adzuna.location_text(raw)
                    # Keep remote / WFH / worldwide; drop pure on-site abroad.
                    remoteish = _adzuna_looks_remote(title, desc, loc, raw)
                    if not remoteish:
                        continue
                    if not is_relevant(title, desc):
                        continue
                    if data_title_lacks_geo(title, desc):
                        continue
                    seen.add(link)
                    raws.append(raw)
                    intl_hits += 1
                    per_country += 1
                    if intl_hits >= intl_budget:
                        break

    raws = raws[:remaining]
    if not raws:
        return []

    # Resolve aggregator links to employer postings, concurrently.
    finals = adzuna.resolve_many([adzuna.url(r) for r in raws])
    resolved = sum(1 for v in finals.values() if v)
    log.info(
        "Adzuna: %d geospatial hits (%d intl remote), %d traced to a real source",
        len(raws), intl_hits, resolved,
    )

    out: list[Candidate] = []
    for raw in raws:
        link = adzuna.url(raw)
        canonical = finals.get(link)
        out.append(Candidate(
            source_url=link,
            source_type=SourceType.AGGREGATOR,
            canonical_url=canonical,
            ats_vendor="adzuna",
            raw_title=adzuna.title(raw),
            raw_snippet=adzuna.employer(raw),
            payload=raw,
        ))
    return out


def _adzuna_looks_remote(title: str, desc: str, loc: str, raw: dict) -> bool:
    """True when an intl Adzuna hit is remote / WFH / worldwide-eligible."""
    blob = f"{title} {desc} {loc} {raw.get('contract_type') or ''}".lower()
    if any(
        token in blob
        for token in (
            "remote",
            "work from home",
            "work-from-home",
            "wfh",
            "telework",
            "telecommute",
            "anywhere",
            "distributed",
            "worldwide",
            "work from anywhere",
            "home based",
            "home-based",
            "hybrid remote",
        )
    ):
        return True
    # Country-only / empty location on a "… remote" query — treat as eligible;
    # pure "London, UK" office rows stay out.
    loc_stripped = (loc or "").strip().lower()
    if not loc_stripped or loc_stripped in {
        "uk", "united kingdom", "england", "scotland", "wales",
        "germany", "france", "netherlands", "canada", "australia",
        "india", "singapore", "europe", "worldwide", "anywhere",
    }:
        return True
    return False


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
        # is_relevant/is_geospatial. Company boilerplate makes descriptions
        # useless here. The broad gate means a geo-native employer's "Data
        # Analyst" posting counts too (docs/search-profile.md).
        if not is_relevant(title, description, strict=True):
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


_USAJOBS_WORKERS = 6


def _discover_usajobs(remaining: int) -> list[Candidate]:
    """Query USAJOBS by occupational series, preferring New England locations.

    The series × location matrix plus keyword sweeps is dozens of independent
    requests — run them concurrently (bounded, it's a government API) instead
    of serially. ``RemoteIndicator`` catches fully-remote federal postings
    that no New England location filter would surface.
    """
    if remaining <= 0:
        return []

    searches: list[dict] = [
        {"JobCategoryCode": series, "LocationName": location}
        for series in config.USAJOBS_SERIES
        for location in config.USAJOBS_LOCATIONS
    ]
    # Remote federal GIS (nationwide telework).
    remote_keywords = [
        "GIS", "geospatial", "cartograph", "remote sensing", "geodesy",
    ]
    searches += [
        {"Keyword": kw, "RemoteIndicator": "True"} for kw in remote_keywords
    ]
    # Adjacent lanes × New England — these are the Boston/MA planner, data
    # analyst, and emergency-management roles series codes alone miss
    # (docs/search-profile.md). Keep the location set small so the matrix
    # stays within a refresh's USAJOBS budget.
    adjacent_keywords = [
        "GIS", "geospatial", "data analyst", "data scientist",
        "transportation planner", "urban planner", "community planner",
        "environmental analyst", "emergency management",
        "intelligence analyst", "cartograph",
    ]
    ne_focus = ["Massachusetts", "Boston, Massachusetts", "New Hampshire",
                "Rhode Island"]
    searches += [
        {"Keyword": kw, "LocationName": loc}
        for kw in adjacent_keywords
        for loc in ne_focus
    ]

    with ThreadPoolExecutor(max_workers=_USAJOBS_WORKERS) as pool:
        batches = list(pool.map(_usajobs_search, searches))

    out: list[Candidate] = []
    for batch in batches:
        out.extend(batch)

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
    # Free plan ≈ 10–20 req/min. Spacing keeps the Boston/NE adjacent queries
    # (front of SEARCH_QUERIES) from burning the whole window on the first few.
    pause_s = config.FIRECRAWL_SEARCH_PAUSE_S
    for i, query in enumerate(queries):
        if len(out) >= remaining:
            break
        if i and pause_s > 0:
            time.sleep(pause_s)
        try:
            # firecrawl-py v4: kwargs directly (no params dict); web results
            # land on ``.web`` as objects with .url/.title/.description.
            result = fc.search(f"{query} jobs", limit=10)
            raw = (
                getattr(result, "web", None)
                or getattr(result, "data", None)
                or (result if isinstance(result, list) else [])
            )
            out.extend(_candidates_from_firecrawl_results(
                [
                    {
                        "url": _fc_field(r, "url"),
                        "title": _fc_field(r, "title"),
                        "description": _fc_field(r, "description"),
                    }
                    for r in raw
                ]
            ))
        except Exception as exc:  # noqa: BLE001 — Firecrawl SDK raises generic exceptions
            log.warning("Firecrawl search for %r failed: %s", query, exc)
            if "rate limit" in str(exc).lower():
                # Free plan window — wait once and retry this query before
                # giving up on the rest of the Indeed/LinkedIn sweep.
                wait_s = max(pause_s * 4, 20.0)
                log.warning(
                    "Firecrawl rate limit — sleeping %.0fs then retrying once", wait_s
                )
                time.sleep(wait_s)
                try:
                    result = fc.search(f"{query} jobs", limit=10)
                    raw = (
                        getattr(result, "web", None)
                        or getattr(result, "data", None)
                        or (result if isinstance(result, list) else [])
                    )
                    out.extend(_candidates_from_firecrawl_results(
                        [
                            {
                                "url": _fc_field(r, "url"),
                                "title": _fc_field(r, "title"),
                                "description": _fc_field(r, "description"),
                            }
                            for r in raw
                        ]
                    ))
                    continue
                except Exception as retry_exc:  # noqa: BLE001
                    log.warning(
                        "Firecrawl retry for %r failed: %s — stopping sweep",
                        query, retry_exc,
                    )
                    break
    return out[:remaining]


def _fc_field(r, name: str):
    """Field from a Firecrawl result across SDK shapes (object, dict, nested
    metadata dict)."""
    value = getattr(r, name, None)
    if value is None and isinstance(r, dict):
        value = r.get(name) or (r.get("metadata") or {}).get(name)
    if value is None:
        metadata = getattr(r, "metadata", None)
        if isinstance(metadata, dict):
            value = metadata.get(name)
    return value


def _candidates_from_usajobs(data: dict) -> list[Candidate]:
    """Parse a USAJOBS /api/search JSON response into Candidates.

    Series × location sweeps (esp. 0089 / 0301 / 1560) return a lot of
    federal admin that has nothing to do with Max's lanes — "Work and Family
    Life Coordinator", "Congressional Aide". Gate on title relevance so those
    stop crowding out real GIS / planning / EM roles.
    """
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
            title = desc.get("PositionTitle") or ""
            summary = (
                (desc.get("UserArea") or {})
                .get("Details", {})
                .get("JobSummary", "")
            ) or ""
            # Strict on the title: USAJOBS descriptions are long and often
            # mention "data" / "analysis" incidentally.
            if not is_relevant(title, summary, strict=True):
                continue
            # Bare federal data titles (clinical Data Scientist, admin analyst)
            # clear is_relevant via the data lane but aren't the GIS hunt —
            # demand a geospatial corroboration in title or description.
            if data_title_lacks_geo(title, summary):
                continue
            out.append(
                Candidate(
                    source_url=url,
                    source_type=SourceType.GOV,
                    raw_title=title,
                    raw_snippet=desc.get("OrganizationName"),
                    payload=desc,
                )
            )
        except (KeyError, IndexError, TypeError):
            continue
    return out


def _candidates_from_firecrawl_results(results: list[dict]) -> list[Candidate]:
    """Convert Firecrawl search result dicts into Candidates.

    Host decides source_type: GIS / municipal boards are ``board``, Indeed /
    LinkedIn / ZipRecruiter are ``aggregator``, everything else starts as
    aggregator until resolve upgrades an ATS URL.
    """
    out = []
    for r in results:
        url = r.get("url")
        if not url:
            continue
        host = _url_host(url)
        if _host_matches(host, GIS_BOARD_HOSTS):
            source_type = SourceType.BOARD
        elif _host_matches(host, AGGREGATOR_HOSTS):
            source_type = SourceType.AGGREGATOR
        else:
            source_type = SourceType.AGGREGATOR
        out.append(
            Candidate(
                source_url=url,
                source_type=source_type,
                raw_title=r.get("title"),
                raw_snippet=r.get("description"),
            )
        )
    return out


def _url_host(url: str) -> str:
    from urllib.parse import urlparse
    return (urlparse(url).hostname or "").lower().removeprefix("www.")


def _host_matches(host: str, hosts: set[str]) -> bool:
    return any(host == h or host.endswith("." + h) for h in hosts)
