"""Niche GIS / local boards that aren't Greenhouse-style JSON APIs.

Indeed and LinkedIn are **not** scraped here — they 403 / JS-wall direct
fetches (PLAN.md). Those surfaces are hunted via Firecrawl ``site:`` search
in :mod:`discover` instead, then resolved to a canonical ATS when possible.

What *can* be fetched key-free with plain HTTP:

* Conservation Job Board — NE state pages, remote region, and the GIS
  category. Listing URLs embed title + location in the slug, so we can gate
  relevance and geography without a detail fetch.

Municipal NeoGov (governmentjobs.com) listing *pages* have no public JSON —
Firecrawl ``site:`` queries still help — but Raven's Roles publishes a
curated NeoGov/agency dump at ``/api/jobs`` (see :mod:`ravensroles`).
Classic GIS boards (gisjobs.com, gjc.org, earthworks-jobs.com) stay on
Firecrawl ``site:`` queries in ``config.SITE_SCOPED_QUERIES``.
"""

from __future__ import annotations

import logging
import re
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urljoin, urlparse

import httpx

from . import config
from .classify import is_relevant
from .models import Candidate, SourceType

log = logging.getLogger(__name__)

USER_AGENT = "gis-jobs-atlas/0.1 (+https://github.com/mapzimus/gis-jobs-map)"
_TIMEOUT = 20.0

# Distinctive single tokens that imply New England (or remote work).
_NE_TOKENS = frozenset({
    "massachusetts", "boston", "cambridge", "salem", "worcester", "springfield",
    "waltham", "somerville", "lexington", "bedford", "natick", "quincy",
    "maine", "augusta",
    "manchester", "concord", "providence",
    "connecticut", "hartford",
    "vermont", "burlington",
})


def _slug_in_ne_or_remote(listing: str) -> bool:
    """True when the listing slug names a NE place or remote *work*.

    ``remote-sensing`` is a discipline, not a workplace — only treat
    ``remote`` as remote-work when it is not the start of that compound.
    """
    tokens = [t.lower() for t in listing.split("-") if t]
    if not tokens:
        return False
    if any(t in _NE_TOKENS for t in tokens):
        return True
    # multi-word state names
    joined = "-".join(tokens)
    if any(s in joined for s in (
        "new-hampshire", "rhode-island", "new-haven", "portland-maine",
    )):
        return True
    # remote-work: exact token "remote" not followed by "sensing"
    for i, t in enumerate(tokens):
        if t == "remote" and (i + 1 >= len(tokens) or tokens[i + 1] != "sensing"):
            return True
    return False


_JOB_LISTING_RE = re.compile(
    r'href="(https://www\.conservationjobboard\.com/job-listing-[^"?#]+'
    r'|/job-listing-[^"?#]+)"',
    re.IGNORECASE,
)


def discover_niche_boards(limit: int) -> list[Candidate]:
    """Key-free niche-board harvest. Empty when ``limit`` is 0."""
    if limit <= 0 or not config.NICHE_BOARD_PAGES:
        return []

    with ThreadPoolExecutor(max_workers=6) as pool:
        batches = list(pool.map(_fetch_page, config.NICHE_BOARD_PAGES))

    out: list[Candidate] = []
    seen: set[str] = set()
    for group in batches:
        for cand in group:
            key = cand.source_url.rstrip("/").split("?")[0]
            if key in seen:
                continue
            seen.add(key)
            out.append(cand)
    log.info("Niche boards: %d candidates across %d pages", len(out), len(batches))
    return out[:limit]


def _fetch_page(page: dict) -> list[Candidate]:
    provider = page.get("provider", "niche")
    url = page["url"]
    try:
        resp = httpx.get(
            url,
            timeout=_TIMEOUT,
            follow_redirects=True,
            headers={"User-Agent": USER_AGENT, "Accept": "text/html"},
        )
        resp.raise_for_status()
    except httpx.HTTPError as exc:
        log.warning("Niche board %s unavailable: %s", url, exc)
        return []

    if provider == "conservation":
        return _parse_conservation(resp.text, base_url=str(resp.url))
    log.warning("Unknown niche board provider %r for %s", provider, url)
    return []


def _parse_conservation(html: str, *, base_url: str) -> list[Candidate]:
    """Pull job-listing links; title + geo hint come from the slug."""
    out: list[Candidate] = []
    seen: set[str] = set()
    for match in _JOB_LISTING_RE.finditer(html):
        absolute = urljoin(base_url, match.group(1)).split("?")[0].rstrip("/")
        if absolute in seen:
            continue
        seen.add(absolute)

        listing = _listing_segment(absolute)
        title = _title_from_conservation_slug(listing)
        if not title:
            continue
        # National GIS category mixes every state — require NE/remote in slug.
        if not _slug_in_ne_or_remote(listing):
            continue
        if not is_relevant(title, "", strict=True):
            continue
        out.append(Candidate(
            source_url=absolute,
            source_type=SourceType.BOARD,
            canonical_url=absolute,
            raw_title=title,
            raw_snippet="Conservation Job Board",
        ))
    return out


def _listing_segment(url: str) -> str:
    parts = [p for p in urlparse(url).path.split("/") if p]
    return next((p for p in parts if p.startswith("job-listing-")), "")


def _title_from_conservation_slug(listing: str) -> str:
    """``job-listing-gis-analyst-boston-massachusetts`` → readable title."""
    if not listing.startswith("job-listing-"):
        return ""
    tokens = [t for t in listing[len("job-listing-"):].replace("--", "-").split("-") if t]
    if not tokens:
        return ""
    return " ".join(t.capitalize() for t in tokens)
