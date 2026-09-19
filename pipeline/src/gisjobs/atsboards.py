"""Key-free access to employers' own job boards.

Greenhouse / Lever / Ashby / BambooHR / Workday / Jibe publish every open
role as **unauthenticated JSON**; iCIMS and Jobvite render their lists
server-side, and small employers (a city HR page, a WordPress careers page)
are one HTML list away. None of it needs an API key or a browser, which is
why :mod:`discover` can find real jobs on a bare checkout and in CI — and
why every row from here is a direct employer source by construction.

One fetch per board per process: :func:`fetch_board` is memoized, so
:mod:`discover` (enumerating a board) and :mod:`extract` (pulling one posting
off it) share a single HTTP round trip instead of refetching Esri's 400-plus
postings once per candidate.

Payload shapes differ per vendor, so the ``posting_*`` accessors normalize the
handful of fields discovery needs. :mod:`extract` still owns full field
mapping — this module only gets the raw records to it.
"""

from __future__ import annotations

import html
import logging
import re
from functools import lru_cache
from urllib.parse import urljoin

import httpx

from . import config, jsonld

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
    if vendor == "icims":
        return _fetch_icims(slug)
    if vendor == "jibe":
        return _fetch_jibe(slug)
    if vendor == "jobvite":
        return _fetch_jobvite(slug)
    if vendor == "html":
        return _fetch_html_board(slug)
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


# Vendors below normalize their records at fetch time (the HTML has no stable
# payload shape worth preserving), so the accessors can treat them alike:
#   {id, title, url, location, description, posted, employment_type, remote}
_NORMALIZED_VENDORS = frozenset({"icims", "jibe", "jobvite", "html"})

_BROWSER_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/128 Safari/537.36"
    ),
    "Accept": "text/html,application/json;q=0.9,*/*;q=0.8",
}

# iCIMS renders its search results server-side, but only for the iframe the
# careers site embeds (``in_iframe=1``); the bare URL returns an empty shell.
_ICIMS_MAX_PAGES = 8
_ICIMS_ANCHOR_RE = re.compile(
    r'<a href="(https?://[^"]+/jobs/(\d+)/[^"?]+/job)[^"]*"[^>]*class="iCIMS_Anchor"'
    r'[^>]*>(.*?)</a>(.*?)(?=<a href="https?://[^"]+/jobs/\d+/[^"?]+/job|<div class="iCIMS_Paginator_Bottom|$)',
    re.DOTALL,
)
_ICIMS_H3_RE = re.compile(r"<h3[^>]*>(.*?)</h3>", re.DOTALL)
_ICIMS_DESC_RE = re.compile(r'class="col-xs-12 description"[^>]*>(.*?)</div>', re.DOTALL)
_ICIMS_FIELD_RE = re.compile(
    r'<dt class="iCIMS_JobHeaderField">\s*(.*?)\s*</dt>\s*<dd class="iCIMS_JobHeaderData">(.*?)</dd>',
    re.DOTALL,
)


def _fetch_icims(slug: str) -> tuple[dict, ...]:
    """Enumerate an iCIMS tenant: ``https://{slug}.icims.com/jobs/search``.

    ``slug`` is the tenant host prefix (``careers-geosyntec``). Pages are
    ``pr=0..``; stop when a page adds nothing new.
    """
    base = f"https://{slug}.icims.com/jobs/search"
    out: list[dict] = []
    seen: set[str] = set()
    try:
        with httpx.Client(
            timeout=_TIMEOUT, follow_redirects=True, headers=_BROWSER_HEADERS,
        ) as client:
            for page in range(_ICIMS_MAX_PAGES):
                resp = client.get(base, params={"ss": 1, "in_iframe": 1, "pr": page})
                resp.raise_for_status()
                added = 0
                for url, job_id, anchor, rest in _ICIMS_ANCHOR_RE.findall(resp.text):
                    if job_id in seen:
                        continue
                    seen.add(job_id)
                    title_m = _ICIMS_H3_RE.search(anchor)
                    title = _flatten(title_m.group(1) if title_m else anchor)
                    desc_m = _ICIMS_DESC_RE.search(rest)
                    fields = {
                        _flatten(k).lower(): _flatten(v)
                        for k, v in _ICIMS_FIELD_RE.findall(rest)
                    }
                    out.append({
                        "id": job_id,
                        "title": title,
                        "url": url,
                        "location": fields.get("job locations") or fields.get("location") or "",
                        "description": _flatten(desc_m.group(1)) if desc_m else "",
                        "posted": None,
                        "employment_type": fields.get("position type"),
                        "remote": fields.get("remote", "").lower().startswith("yes"),
                    })
                    added += 1
                if not added:
                    break
    except (httpx.HTTPError, ValueError) as exc:
        log.warning("iCIMS board %s unavailable: %s", slug, exc)
    return tuple(out)


# Jibe (iCIMS' career-site product) exposes the same JSON its own search page
# uses: ``/api/jobs?keywords=&page=&limit=``. Records carry the full
# description, so extraction needs no second request.
_JIBE_LIMIT = 100
_JIBE_MAX_PAGES = 5
_JIBE_SEARCH_TERMS = (
    "GIS", "geospatial", "lidar", "survey", "planner", "data analyst",
)


def _fetch_jibe(slug: str) -> tuple[dict, ...]:
    """``slug`` is the careers host (``careers.trccompanies.com``)."""
    base = f"https://{slug}/api/jobs"
    out: list[dict] = []
    seen: set[str] = set()
    try:
        with httpx.Client(
            timeout=_TIMEOUT, follow_redirects=True, headers=_BROWSER_HEADERS,
        ) as client:
            for term in _JIBE_SEARCH_TERMS:
                for page in range(1, _JIBE_MAX_PAGES + 1):
                    resp = client.get(
                        base,
                        params={"keywords": term, "page": page, "limit": _JIBE_LIMIT},
                        headers={"Accept": "application/json"},
                    )
                    resp.raise_for_status()
                    payload = resp.json()
                    jobs = payload.get("jobs") if isinstance(payload, dict) else None
                    if not isinstance(jobs, list) or not jobs:
                        break
                    for job in jobs:
                        data = job.get("data") if isinstance(job, dict) else None
                        if not isinstance(data, dict):
                            continue
                        job_id = str(data.get("slug") or data.get("req_id") or "")
                        if not job_id or job_id in seen:
                            continue
                        seen.add(job_id)
                        city = data.get("city") or ""
                        state = data.get("state") or ""
                        location = data.get("full_location") or ", ".join(
                            p for p in (city, state) if p
                        )
                        remote = str(data.get("location_type") or "").upper() == "REMOTE"
                        out.append({
                            "id": job_id,
                            "title": data.get("title") or "",
                            "url": f"https://{slug}/jobs/{job_id}",
                            "location": location,
                            "description": data.get("description") or "",
                            "posted": data.get("posted_date") or data.get("create_date"),
                            "employment_type": data.get("employment_type"),
                            "remote": remote,
                        })
                    total = int(payload.get("totalCount") or payload.get("count") or 0)
                    if page * _JIBE_LIMIT >= total:
                        break
    except (httpx.HTTPError, ValueError) as exc:
        log.warning("Jibe board %s unavailable: %s", slug, exc)
    return tuple(out)


# Jobvite lists every posting on one server-rendered page.
_JOBVITE_ROW_RE = re.compile(
    r'<td class="jv-job-list-name">\s*<a href="/([^/"]+)/job/([A-Za-z0-9]+)"[^>]*>(.*?)</a>\s*</td>'
    r'\s*<td class="jv-job-list-location">(.*?)</td>',
    re.DOTALL,
)


def _fetch_jobvite(slug: str) -> tuple[dict, ...]:
    """``slug`` is the Jobvite company id (``camsyscareers``)."""
    url = f"https://jobs.jobvite.com/{slug}/"
    try:
        resp = httpx.get(
            url, timeout=_TIMEOUT, follow_redirects=True, headers=_BROWSER_HEADERS,
        )
        resp.raise_for_status()
    except httpx.HTTPError as exc:
        log.warning("Jobvite board %s unavailable: %s", slug, exc)
        return ()
    out: list[dict] = []
    seen: set[str] = set()
    for _company, job_id, title, location in _JOBVITE_ROW_RE.findall(resp.text):
        if job_id in seen:
            continue
        seen.add(job_id)
        location = _flatten(location)
        out.append({
            "id": job_id,
            "title": _flatten(title),
            "url": f"https://jobs.jobvite.com/{slug}/job/{job_id}",
            "location": location,
            "description": "",
            "posted": None,
            "employment_type": None,
            # "Open, United States" is Jobvite-speak for any office or home.
            "remote": location.lower().startswith("open"),
        })
    return tuple(out)


def _fetch_html_board(slug: str) -> tuple[dict, ...]:
    """A plain HTML careers page: ``config.HTML_BOARDS[slug]``.

    Each entry gives the list URL and a regex whose first group is the job
    link; the link text is the title. City HR pages and WordPress careers
    pages are exactly this shape.
    """
    board = config.HTML_BOARDS.get(slug)
    if not board:
        log.warning("No HTML_BOARDS entry for %r", slug)
        return ()
    page = jsonld.fetch_html(board["list_url"], timeout=_TIMEOUT)
    if page is None:
        log.warning("HTML board %s unavailable", slug)
        return ()
    pattern = re.compile(
        r'href="(' + board["link_pattern"] + r')"[^>]*>(.*?)</a>', re.DOTALL
    )
    # WordPress card layouts put the title in a sibling element and only the
    # location inside the link; ``title: "slug"`` reads the role off the URL
    # ("gis-analyst-2" → "Gis Analyst 2"), good enough to gate relevance, and
    # extraction replaces it with the page's real title.
    slug_titles = board.get("title") == "slug"
    out: list[dict] = []
    seen: set[str] = set()
    for href, text in pattern.findall(page):
        url = urljoin(board["list_url"], html.unescape(href))
        text = _flatten(text)
        if slug_titles:
            title = _title_from_slug(url)
            location = text
        else:
            title = text
            location = board.get("location") or ""
        if not title:
            continue
        if url in seen:
            # A second link to the same job with better text (LandTech's
            # arrow icon link is empty; the heading link carries the place).
            if slug_titles and text:
                for row in out:
                    if row["url"] == url and not row["location"]:
                        row["location"] = text
            continue
        seen.add(url)
        out.append({
            "id": url,
            "title": title,
            "url": url,
            "location": location,
            "description": "",
            "posted": None,
            "employment_type": None,
            "remote": False,
            "title_from_slug": slug_titles,
        })
    for row in out:
        if not row["location"]:
            row["location"] = board.get("location") or ""
    return tuple(out)


def _title_from_slug(url: str) -> str:
    tail = url.rstrip("/").rsplit("/", 1)[-1]
    tail = re.sub(r"[?#].*$", "", tail)
    words = [w for w in re.split(r"[-_]+", tail) if w]
    return " ".join(w.capitalize() for w in words)


_TAG_RE = re.compile(r"<[^>]+>")


def _flatten(text: str) -> str:
    """Tags out, entities decoded, whitespace collapsed."""
    return re.sub(r"\s+", " ", html.unescape(_TAG_RE.sub(" ", text or ""))).strip()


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
    if vendor in _NORMALIZED_VENDORS:
        return raw.get("title") or ""
    if vendor == "lever":
        return raw.get("text") or ""
    if vendor == "bamboo":
        return raw.get("jobOpeningName") or ""
    return raw.get("title") or ""


def posting_description(vendor: str, raw: dict) -> str:
    """Raw (possibly HTML) description text, for relevance matching only."""
    if vendor in _NORMALIZED_VENDORS:
        return raw.get("description") or ""
    if vendor == "greenhouse":
        return raw.get("content") or ""
    if vendor == "lever":
        return raw.get("descriptionPlain") or raw.get("description") or ""
    return raw.get("descriptionHtml") or raw.get("descriptionPlain") or ""


def posting_url(vendor: str, slug: str, raw: dict) -> str | None:
    """The canonical public URL of this posting on the employer's board."""
    if vendor in _NORMALIZED_VENDORS:
        return raw.get("url") or None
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


def posting_record(vendor: str, slug: str, posting_id: str) -> dict | None:
    """The raw record for one posting id on a board (memoized fetch)."""
    for raw in fetch_board(vendor, slug):
        if posting_id and posting_id == posting_id_of(vendor, raw):
            return raw
    return None


def posting_id_of(vendor: str, raw: dict) -> str | None:
    return posting_id(vendor, raw)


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
    if vendor in _NORMALIZED_VENDORS:
        if raw.get("remote") and not raw.get("location"):
            return "Remote"
        return raw.get("location") or ""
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
