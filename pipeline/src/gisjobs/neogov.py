"""NeoGov (governmentjobs.com): the missing New England municipal layer.

Towns, cities, counties, RPCs, and MPOs across MA/NH/RI post here — the exact
public-sector lane the ATS registry can't see (docs/search-profile.md calls
it Max's deepest). Two facts make it a clean key-free source:

* The search page is SERVER-RENDERED: plain ``<li class="job-item">`` cards
  with title/org/location/salary, no JS or key needed.
* Every detail page embeds a schema.org **JobPosting** ld+json block with
  structured salary, employment type, org, date, and full (HTML-escaped)
  description.

Flow per refresh: fetch each configured search (keyword × state) → parse
cards → gate titles with :func:`~gisjobs.classify.is_relevant` → fetch ld+json
detail for the survivors (bounded) → Candidates whose ``payload`` carries the
complete record, so extraction is free.

governmentjobs.com is the agencies' official application portal
(``directApply`` in their own markup), so these are ``SourceType.GOV`` with
the detail URL as canonical — apply happens right there.
"""

from __future__ import annotations

import html as html_mod
import json
import logging
import re
from concurrent.futures import ThreadPoolExecutor

import httpx

from . import config
from .classify import is_relevant
from .models import Candidate, SourceType

log = logging.getLogger(__name__)

# A browser-ish UA: the site serves curl-style agents a bot page.
_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/126.0 Safari/537.36 gis-jobs-atlas"
)
_TIMEOUT = 20.0
_LIST_WORKERS = 4
_DETAIL_WORKERS = 6

_BASE = "https://www.governmentjobs.com"

# Two-step parse: card blocks first, then fields within each block. A single
# lazy regex with an optional org group silently skips the org (the lazy .*?
# is satisfied without ever entering the optional part).
_CARD_BLOCK_RE = re.compile(r'<li class="job-item".*?</li>', re.DOTALL)
_CARD_LINK_RE = re.compile(
    r'class="job-details-link"\s+href="(/jobs/[^"]+)"[^>]*>([^<]+)</a>'
)
_CARD_ORG_RE = re.compile(r'job-organization[^>]*>([^<]*)</div>')

_LDJSON_RE = re.compile(
    r'<script type="application/ld\+json">(.*?)</script>', re.DOTALL
)

_EMPLOYMENT_MAP = {
    "FULL_TIME": "full_time", "PART_TIME": "part_time", "CONTRACTOR": "contract",
    "CONTRACT": "contract", "TEMPORARY": "temporary", "INTERN": "internship",
}


def discover_neogov(limit: int) -> list[Candidate]:
    """Search → gate → detail-fetch → Candidates. Never raises."""
    if limit <= 0 or not config.NEOGOV_SEARCHES:
        return []

    with ThreadPoolExecutor(max_workers=_LIST_WORKERS) as pool:
        pages = list(pool.map(_fetch_search, config.NEOGOV_SEARCHES))

    # Gate on card titles first so detail fetches are spent on real targets.
    hits: list[tuple[str, str, str]] = []  # (url, title, org)
    seen: set[str] = set()
    for cards in pages:
        for url, title, org in cards:
            key = url.split("?")[0]
            if key in seen or not is_relevant(title):
                continue
            seen.add(key)
            hits.append((url, title, org))
    hits = hits[: config.NEOGOV_MAX_DETAILS]

    with ThreadPoolExecutor(max_workers=_DETAIL_WORKERS) as pool:
        payloads = list(pool.map(lambda h: _fetch_detail(h[0]), hits))

    out: list[Candidate] = []
    for (url, title, org), payload in zip(hits, payloads):
        record = payload or {}
        record.setdefault("title", title)
        record.setdefault("org", org)
        out.append(Candidate(
            source_url=url,
            source_type=SourceType.GOV,
            ats_vendor="neogov",
            canonical_url=url,
            raw_title=record.get("title") or title,
            raw_snippet=record.get("org") or org,
            payload=record,
        ))
    log.info(
        "NeoGov: %d relevant postings across %d searches (%d detail fetches)",
        len(out), len(config.NEOGOV_SEARCHES), len(hits),
    )
    return out[:limit]


def _fetch_search(search: tuple[str, str]) -> list[tuple[str, str, str]]:
    keyword, location = search
    try:
        resp = httpx.get(
            f"{_BASE}/jobs",
            params={"keyword": keyword, "location": location},
            timeout=_TIMEOUT,
            follow_redirects=True,
            headers={"User-Agent": _UA, "Accept": "text/html"},
        )
        resp.raise_for_status()
    except httpx.HTTPError as exc:
        log.warning("NeoGov search %s/%s failed: %s", keyword, location, exc)
        return []
    return parse_search_cards(resp.text)


def parse_search_cards(page: str) -> list[tuple[str, str, str]]:
    """``(absolute_url, title, organization)`` per job card. Pure logic."""
    out = []
    for block in _CARD_BLOCK_RE.findall(page or ""):
        link = _CARD_LINK_RE.search(block)
        if not link:
            continue
        href = link.group(1).strip()
        title = html_mod.unescape(link.group(2)).strip()
        org_match = _CARD_ORG_RE.search(block)
        org = html_mod.unescape(org_match.group(1).strip()) if org_match else ""
        if href and title:
            out.append((_BASE + href, title, org))
    return out


def _fetch_detail(url: str) -> dict | None:
    try:
        resp = httpx.get(
            url, timeout=_TIMEOUT, follow_redirects=True,
            headers={"User-Agent": _UA, "Accept": "text/html"},
        )
        resp.raise_for_status()
    except httpx.HTTPError as exc:
        log.info("NeoGov detail %s failed: %s", url, exc)
        return None
    return parse_job_posting(resp.text)


def parse_job_posting(page: str) -> dict | None:
    """Extract the schema.org JobPosting from a detail page. Pure logic.

    Returns a normalized dict or None when no JobPosting block parses. The
    description arrives HTML-escaped inside the JSON; it is passed through
    as-is — extract.py's ``_strip_html`` unescapes before stripping.
    """
    for block in _LDJSON_RE.findall(page):
        try:
            data = json.loads(block.strip())
        except (json.JSONDecodeError, ValueError):
            continue
        if not isinstance(data, dict) or data.get("@type") != "JobPosting":
            continue

        org = (data.get("hiringOrganization") or {})
        location = (data.get("jobLocation") or {})
        address = (location.get("address") or {}) if isinstance(location, dict) else {}
        salary = (data.get("baseSalary") or {})
        value = (salary.get("value") or {}) if isinstance(salary, dict) else {}
        yearly = str(value.get("unitText") or "").upper().startswith("YEAR")

        return {
            "title": data.get("title"),
            "org": org.get("name") if isinstance(org, dict) else None,
            "description": data.get("description") or "",
            "posted_date": data.get("datePosted"),
            "employment_type": _EMPLOYMENT_MAP.get(
                str(data.get("employmentType") or "").upper()
            ),
            "locality": address.get("addressLocality"),
            "region": address.get("addressRegion"),
            "salary_min": _num(value.get("minValue")) if yearly else None,
            "salary_max": _num(value.get("maxValue")) if yearly else None,
            "remote": str(data.get("jobLocationType") or "").upper() == "TELECOMMUTE",
        }
    return None


def _num(value) -> int | None:
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return None
