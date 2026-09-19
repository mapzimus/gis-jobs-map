"""schema.org ``JobPosting`` extraction from any job page.

This is the free replacement for Firecrawl ``extract``. Google for Jobs only
indexes postings that embed a ``JobPosting`` block in
``<script type="application/ld+json">``, so nearly every ATS-rendered page
(iCIMS, Jibe, Jobvite, NeoGov, SmartRecruiters, Greenhouse-hosted, Workday)
ships the whole posting as clean JSON: title, description, hiring
organization, location, date posted, employment type, salary. One plain HTTP
GET, no key, no browser.

Two layers, kept apart so the parsing is testable offline:

* :func:`parse_jobposting` / :func:`parse_page_fallback` — pure functions,
  HTML string in, normalized dict out.
* :func:`fetch_jobposting` — the HTTP call around them.

The normalized dict is the same shape for every caller::

    {title, employer, description, location, remote, posted,
     employment_type, salary_min, salary_max, url}
"""

from __future__ import annotations

import html as html_lib
import json
import logging
import re
import urllib.error
import urllib.request

import httpx

log = logging.getLogger(__name__)

# A browser UA: iCIMS, Jibe and several municipal sites serve a bot-check
# page to unknown agents but plain HTML to a browser string.
BROWSER_UA = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/128 Safari/537.36"
)
_TIMEOUT = 25.0
_MAX_DESCRIPTION = 12_000

_LD_RE = re.compile(
    r"<script[^>]*type=[\"']application/ld\+json[\"'][^>]*>(.*?)</script>",
    re.IGNORECASE | re.DOTALL,
)
_TAG_RE = re.compile(r"<[^>]+>")
_WS_RE = re.compile(r"\s+")
_TITLE_RE = re.compile(r"<title[^>]*>(.*?)</title>", re.IGNORECASE | re.DOTALL)
_H1_RE = re.compile(r"<h1[^>]*>(.*?)</h1>", re.IGNORECASE | re.DOTALL)
# ``\b`` matters: without it ``<head`` also matches ``<header>`` and the
# non-greedy body then runs to a far-away ``</head>``, eating the posting.
_DROP_BLOCKS_RE = re.compile(
    r"<(head|script|style|nav|header|footer|noscript|title)\b[^>]*>.*?</\1\s*>",
    re.IGNORECASE | re.DOTALL,
)


def strip_html(text: str | None) -> str:
    """Flatten markup to whitespace-normalized plain text."""
    if not text:
        return ""
    cleaned = _TAG_RE.sub(" ", html_lib.unescape(str(text)))
    return _WS_RE.sub(" ", html_lib.unescape(cleaned)).strip()


_PAGE_HEADERS = {
    "User-Agent": BROWSER_UA,
    "Accept": "text/html,application/xhtml+xml,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
}


def fetch_html(url: str, *, timeout: float = _TIMEOUT) -> str | None:
    """GET a page as a browser would. ``None`` on any HTTP failure.

    Some municipal hosts (Pantheon/Varnish fronts, e.g. worcesterma.gov)
    answer httpx with 403 yet serve the stdlib client with identical headers,
    so a 403 gets one retry through ``urllib`` before giving up.
    """
    try:
        resp = httpx.get(
            url, timeout=timeout, follow_redirects=True, headers=_PAGE_HEADERS,
        )
        if resp.status_code == 403:
            return _fetch_html_stdlib(url, timeout=timeout)
        resp.raise_for_status()
    except httpx.HTTPError as exc:
        log.info("page fetch failed %s: %s", url, exc)
        return None
    return resp.text


def _fetch_html_stdlib(url: str, *, timeout: float) -> str | None:
    req = urllib.request.Request(url, headers=_PAGE_HEADERS)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310 — https job pages
            charset = resp.headers.get_content_charset() or "utf-8"
            return resp.read().decode(charset, errors="replace")
    except (urllib.error.URLError, OSError, ValueError) as exc:
        log.info("page fetch failed %s: %s", url, exc)
        return None


def fetch_jobposting(url: str, *, fallback: bool = False) -> dict | None:
    """Fetch ``url`` and return its normalized JobPosting.

    With ``fallback`` the page title + body text stand in when no structured
    block exists (small municipal and WordPress career pages).
    """
    text = fetch_html(url)
    if text is None:
        return None
    posting = parse_jobposting(text)
    if posting is None and fallback:
        posting = parse_page_fallback(text)
    if posting is not None and not posting.get("url"):
        posting["url"] = url
    return posting


# ---------------------------------------------------------------------------
# Pure parsing
# ---------------------------------------------------------------------------

def parse_jobposting(page: str) -> dict | None:
    """Return the first ``JobPosting`` block on a page, normalized, or ``None``."""
    for raw in _LD_RE.findall(page or ""):
        try:
            data = json.loads(raw.strip())
        except ValueError:
            # Some sites leave HTML comments or trailing commas in the block.
            cleaned = re.sub(r"<!--.*?-->", "", raw, flags=re.DOTALL).strip()
            try:
                data = json.loads(cleaned)
            except ValueError:
                continue
        for node in _iter_nodes(data):
            if _is_jobposting(node):
                return _normalize(node)
    return None


def parse_page_fallback(page: str) -> dict | None:
    """Title + body text when a page has no structured posting.

    Good enough to give the matcher something to read; the trust scorer still
    treats such rows as employer-hosted only when the resolver said so.
    """
    if not page:
        return None
    # The <title> tag is the more reliable of the two: an <h1> often carries
    # a label ("Job Position Director of Geomatics"), while <title> is
    # "Role - Site" or "Role | Site", which the split below handles.
    title = ""
    for pattern in (_TITLE_RE, _H1_RE):
        for m in pattern.finditer(page):
            candidate = strip_html(m.group(1))
            if candidate:
                title = candidate
                break
        if title:
            break
    if not title:
        return None
    # "GIS Analyst II - LandTech Consultants Inc." / "Junior Engineer | City":
    # keep the role, drop the site-name suffix. A pipe is always a site
    # separator; a dash only when it is the last one (roles use dashes too:
    # "JUNIOR CIVIL ENGINEER, GRADE 3 - WATER OPERATIONS | City of Worcester").
    title = re.split(r"\s+\|\s+", title, maxsplit=1)[0].strip()
    if re.search(r"\s+[-–—]\s+", title) and not re.search(r"\s+\|\s+", strip_html(_TITLE_RE.search(page).group(1)) if _TITLE_RE.search(page) else ""):
        title = re.split(r"\s+[-–—]\s+(?=[^-–—]*$)", title, maxsplit=1)[0].strip() or title
    body = strip_html(_DROP_BLOCKS_RE.sub(" ", page))
    start = body.find(title)
    if start > 0:
        body = body[start:]
    return {
        "title": title,
        "employer": None,
        "description": body[:_MAX_DESCRIPTION],
        "location": None,
        "remote": False,
        "posted": None,
        "employment_type": None,
        "salary_min": None,
        "salary_max": None,
        "url": None,
    }


def _iter_nodes(data):
    """Walk a JSON-LD document: a node, a list, or a ``@graph``."""
    if isinstance(data, list):
        for item in data:
            yield from _iter_nodes(item)
    elif isinstance(data, dict):
        yield data
        graph = data.get("@graph")
        if isinstance(graph, list):
            for item in graph:
                yield from _iter_nodes(item)


def _is_jobposting(node: dict) -> bool:
    kind = node.get("@type")
    if isinstance(kind, list):
        return any(str(k).lower() == "jobposting" for k in kind)
    return str(kind or "").lower() == "jobposting"


def _normalize(node: dict) -> dict:
    org = node.get("hiringOrganization")
    employer = None
    if isinstance(org, dict):
        employer = _text(org.get("name"))
    elif isinstance(org, str):
        employer = _text(org)

    location, remote = _location(node)
    salary_min, salary_max = _salary(node.get("baseSalary"))
    employment = node.get("employmentType")
    if isinstance(employment, list):
        employment = employment[0] if employment else None

    return {
        "title": _text(node.get("title")) or _text(node.get("name")),
        "employer": employer,
        "description": strip_html(node.get("description"))[:_MAX_DESCRIPTION],
        "location": location,
        "remote": remote,
        "posted": _text(node.get("datePosted")),
        "employment_type": _text(employment),
        "salary_min": salary_min,
        "salary_max": salary_max,
        "url": _text(node.get("url")),
    }


def _text(value) -> str | None:
    if value is None:
        return None
    text = strip_html(str(value)) if isinstance(value, str) else str(value)
    return text or None


def _location(node: dict) -> tuple[str | None, bool]:
    """``(location text, remote)`` from jobLocation / jobLocationType."""
    remote = str(node.get("jobLocationType") or "").upper() == "TELECOMMUTE"
    places = node.get("jobLocation")
    if isinstance(places, dict):
        places = [places]
    if not isinstance(places, list):
        places = []
    for place in places:
        if not isinstance(place, dict):
            continue
        address = place.get("address")
        if isinstance(address, str):
            text = strip_html(address)
            if text:
                return text, remote
            continue
        if not isinstance(address, dict):
            name = _text(place.get("name"))
            if name:
                return name, remote
            continue
        parts = [
            _text(address.get("addressLocality")),
            _text(address.get("addressRegion")),
        ]
        country = address.get("addressCountry")
        if isinstance(country, dict):
            country = country.get("name")
        country = _text(country)
        if country and country.upper() not in ("US", "USA", "UNITED STATES"):
            parts.append(country)
        text = ", ".join(p for p in parts if p)
        if text:
            return text, remote
    if remote:
        requirements = node.get("applicantLocationRequirements")
        if isinstance(requirements, dict):
            requirements = [requirements]
        if isinstance(requirements, list):
            names = [
                _text(r.get("name")) for r in requirements if isinstance(r, dict)
            ]
            names = [n for n in names if n]
            if names:
                return "Remote - " + ", ".join(names), True
        return "Remote", True
    return None, remote


def _salary(base) -> tuple[int | None, int | None]:
    if not isinstance(base, dict):
        return None, None
    value = base.get("value")
    if isinstance(value, dict):
        lo = _num(value.get("minValue"))
        hi = _num(value.get("maxValue"))
        if lo is None and hi is None:
            single = _num(value.get("value"))
            lo = hi = single
    else:
        lo = hi = _num(value)
    # Hourly rates are not annual salaries — leave them out rather than
    # flag a $28/hr posting as "below the floor".
    unit = str((value if isinstance(value, dict) else base).get("unitText") or "").upper()
    if unit in ("HOUR", "DAY", "WEEK"):
        return None, None
    if lo is not None and lo < 1000 and hi is not None and hi < 1000:
        return None, None
    return lo, hi


def _num(value) -> int | None:
    if value is None or value == "":
        return None
    try:
        return int(float(str(value).replace(",", "")))
    except (TypeError, ValueError):
        return None
