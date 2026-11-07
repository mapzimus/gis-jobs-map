"""Extract structured fields from a canonical posting.

Strategy (PLAN.md -> "Canonical-source strategy", steps 2-3):
  1. Greenhouse / Lever / Ashby: clean public JSON APIs — preferred path.
  2. USAJOBS: /api/search with PositionID filter.
  3. Workday / iCIMS / SmartRecruiters / employer sites: Firecrawl
     ``extract`` (JSON-schema mode) — fallback when no public API exists.

Returns a PARTIAL Job (geocode/score fields are filled downstream by
pipeline._enrich).  Returns ``None`` on unrecoverable failure so the
orchestrator can log and continue rather than crash.
"""

from __future__ import annotations

import html
import logging
import re
from datetime import datetime, timezone
from urllib.parse import urlparse

import httpx

from . import adzuna, atsboards, config
from .models import Candidate, Job, SourceType
from .remoteboards import normalize_employment_type

log = logging.getLogger(__name__)

try:
    from firecrawl import FirecrawlApp
except ImportError:  # pragma: no cover
    FirecrawlApp = None  # type: ignore[assignment,misc]

_USAJOBS_ENDPOINT = "https://data.usajobs.gov/api/search"
_FIRST_SEEN = datetime.now(timezone.utc).isoformat()


def extract(candidate: Candidate) -> Job | None:
    """Turn one resolved Candidate into a (partial) Job, or ``None`` on failure."""
    vendor = candidate.ats_vendor

    # Adzuna carries the whole posting inline, so it is extractable even when
    # the trace home failed. Dropping those would discard real New England
    # jobs over a redirect that didn't resolve; keeping them with a null
    # canonicalUrl lets the trust scorer mark them "untraceable", which is the
    # honest outcome — the Adzuna link still applies.
    if vendor == "adzuna":
        try:
            return _extract_adzuna(candidate)
        except Exception as exc:  # noqa: BLE001
            log.warning("Adzuna extract failed for %s: %s", candidate.source_url, exc)
            return None

    if candidate.canonical_url is None:
        # Aggregator-only with no traceable source — nothing to extract.
        return None

    try:
        if vendor == "remoteboard":
            return _extract_remoteboard(candidate)
        if vendor == "neogov":
            return _extract_neogov(candidate)
        if vendor == "seed":
            return _extract_seed(candidate)
        if candidate.source_type == SourceType.GOV:
            return _extract_usajobs_detail(candidate)
        if vendor == "greenhouse":
            return _extract_via_greenhouse_api(candidate)
        if vendor == "lever":
            return _extract_via_lever_api(candidate)
        if vendor == "ashby":
            return _extract_via_ashby_api(candidate)
        if vendor == "bamboo":
            return _extract_via_bamboo(candidate)
        if vendor == "workday" and candidate.ats_slug:
            return _extract_via_workday(candidate)
        # iCIMS, SmartRecruiters, employer sites → Firecrawl fallback
        return _extract_via_firecrawl(candidate)
    except httpx.HTTPError as exc:
        log.warning("HTTP error extracting %s: %s", candidate.canonical_url, exc)
        return None
    except Exception as exc:  # noqa: BLE001
        log.warning("Unexpected error extracting %s: %s", candidate.canonical_url, exc)
        return None


# ---------------------------------------------------------------------------
# Greenhouse public API  (no auth required)
# https://boards-api.greenhouse.io/v1/boards/{slug}/jobs?content=true
# ---------------------------------------------------------------------------

def _extract_via_greenhouse_api(candidate: Candidate) -> Job | None:
    slug = candidate.ats_slug or _gh_slug(candidate.canonical_url or "")
    if not slug:
        return None
    posting_id = _posting_id(candidate)
    if posting_id is None:
        return None
    jobs = atsboards.fetch_board("greenhouse", slug)
    match = next((j for j in jobs if str(j.get("id")) == posting_id), None)
    if match is None:
        return None
    return _extract_greenhouse(slug, posting_id, match)


def _extract_greenhouse(slug: str, job_id: int | str, data: dict) -> Job | None:
    content_raw = data.get("content") or ""
    description = _strip_html(content_raw)
    location_text = atsboards.posting_location("greenhouse", data)
    city, state, country, remote = _parse_location(location_text)
    return Job(
        id="pending",
        title=data.get("title", ""),
        employer=atsboards.board_employer("greenhouse", slug),
        remote=remote,
        sourceUrl=data.get("absolute_url") or f"https://boards.greenhouse.io/{slug}/jobs/{job_id}",
        canonicalUrl=data.get("absolute_url") or f"https://boards.greenhouse.io/{slug}/jobs/{job_id}",
        sourceType=SourceType.ATS,
        atsVendor="greenhouse",
        city=city,
        state=state,
        country=country,
        locationLabel=location_text or None,
        description=description,
        postedDate=_iso_date(data.get("updated_at")),
        firstSeen=_FIRST_SEEN,
        trustScore=0,
    )


def _posting_id(candidate: Candidate) -> str | None:
    """The board id for this posting: the discovered one, else the URL tail.

    Discovery records the id straight off the board. Falling back to the last
    path segment only works for URLs shaped like ".../jobs/{id}" — an
    employer's custom career URL ("esri.com/careers/123?gh_jid=123") would
    otherwise yield "123?gh_jid=123" and match nothing.
    """
    if candidate.ats_posting_id:
        return candidate.ats_posting_id
    url = (candidate.canonical_url or "").split("?")[0].rstrip("/")
    tail = url.split("/")[-1]
    return tail or None


def _gh_slug(url: str) -> str | None:
    # https://boards.greenhouse.io/{slug}/jobs/{id}
    # https://job-boards.greenhouse.io/{slug}/jobs/{id}
    m = re.search(r"greenhouse\.io/([^/]+)/jobs/", url)
    return m.group(1) if m else None


# ---------------------------------------------------------------------------
# Lever public API  (no auth required)
# https://api.lever.co/v0/postings/{slug}?mode=json
# ---------------------------------------------------------------------------

def _extract_via_lever_api(candidate: Candidate) -> Job | None:
    slug = candidate.ats_slug or _lever_slug(candidate.canonical_url or "")
    if not slug:
        return None
    posting_id = _posting_id(candidate)
    postings = atsboards.fetch_board("lever", slug)
    match = next((p for p in postings if str(p.get("id")) == posting_id), None)
    if match is None and postings:
        match = postings[0]  # fall back to first if id lookup fails
    if match is None:
        return None
    return _extract_lever(slug, match)


def _extract_lever(slug: str, data: dict) -> Job | None:
    location = atsboards.posting_location("lever", data)
    city, state, country, remote = _parse_location(location)
    commitment = (data.get("categories") or {}).get("commitment")
    sal = data.get("salaryRange") or {}
    # Lever epoch timestamps are milliseconds
    created_ms = data.get("createdAt")
    posted = None
    if created_ms:
        try:
            posted = datetime.fromtimestamp(int(created_ms) / 1000, tz=timezone.utc).date().isoformat()
        except (ValueError, OSError):
            pass
    return Job(
        id="pending",
        title=data.get("text", ""),
        employer=atsboards.board_employer("lever", slug),
        sourceUrl=data.get("hostedUrl", ""),
        canonicalUrl=data.get("hostedUrl"),
        sourceType=SourceType.ATS,
        atsVendor="lever",
        city=city,
        state=state,
        country=country,
        locationLabel=location or None,
        remote=remote,
        employmentType=normalize_employment_type(commitment),
        salaryMin=sal.get("min") if sal else None,
        salaryMax=sal.get("max") if sal else None,
        description=_strip_html(data.get("descriptionPlain") or data.get("description") or ""),
        postedDate=posted,
        firstSeen=_FIRST_SEEN,
        trustScore=0,
    )


def _lever_slug(url: str) -> str | None:
    # https://jobs.lever.co/{slug}/{id}
    m = re.search(r"jobs\.lever\.co/([^/]+)/", url)
    return m.group(1) if m else None


# ---------------------------------------------------------------------------
# Ashby public API  (no auth required)
# https://api.ashbyhq.com/posting-api/job-board/{slug}
# ---------------------------------------------------------------------------

def _extract_via_ashby_api(candidate: Candidate) -> Job | None:
    slug = candidate.ats_slug or _ashby_slug(candidate.canonical_url or "")
    if not slug:
        return None
    posting_id = _posting_id(candidate)
    jobs = atsboards.fetch_board("ashby", slug)
    match = next((j for j in jobs if str(j.get("id")) == posting_id), None)
    if match is None:
        return None
    return _extract_ashby(slug, match)


def _extract_ashby(slug: str, data: dict) -> Job | None:
    location = atsboards.posting_location("ashby", data)
    city, state, country, location_remote = _parse_location(location)
    remote = bool(data.get("isRemote")) or location_remote
    if remote:
        # Remote-first boards list a nominal office; keep the employer country
        # (globe pin) but drop the misleading city/state pin.
        city = state = None
    comp = data.get("compensationTierSummary") or ""
    sal_min, sal_max = _parse_salary_text(comp)
    return Job(
        id="pending",
        title=data.get("title", ""),
        employer=atsboards.board_employer("ashby", slug),
        sourceUrl=data.get("jobUrl", ""),
        canonicalUrl=data.get("jobUrl"),
        sourceType=SourceType.ATS,
        atsVendor="ashby",
        city=city,
        state=state,
        country=country,
        locationLabel=location or None,
        remote=remote,
        employmentType=normalize_employment_type(data.get("employmentType")),
        salaryMin=sal_min,
        salaryMax=sal_max,
        description=_strip_html(data.get("descriptionHtml") or ""),
        postedDate=_iso_date(data.get("publishedAt")),
        firstSeen=_FIRST_SEEN,
        trustScore=0,
    )


def _ashby_slug(url: str) -> str | None:
    # https://jobs.ashbyhq.com/{slug}/{id}
    m = re.search(r"ashbyhq\.com/([^/]+)/", url)
    return m.group(1) if m else None


# ---------------------------------------------------------------------------
# USAJOBS detail fetch
# ---------------------------------------------------------------------------

def _extract_usajobs_detail(candidate: Candidate) -> Job | None:
    """Build the Job from the descriptor captured at discovery.

    NEVER re-query by URL-tail id: the /api/search endpoint silently ignores
    an unmatched ``PositionID`` filter and returns its default first result,
    which turned every federal candidate into the same unrelated posting.
    The discovery response already carries the full MatchedObjectDescriptor.
    """
    desc = candidate.payload
    if not desc:
        log.warning(
            "USAJOBS candidate %s has no captured descriptor — skipping",
            candidate.source_url,
        )
        return None

    remunerations = desc.get("PositionRemuneration") or []
    sal_min = sal_max = None
    for r in remunerations:
        try:
            sal_min = int(float(r["MinimumRange"]))
            sal_max = int(float(r["MaximumRange"]))
        except (KeyError, ValueError, TypeError):
            pass

    locations = desc.get("PositionLocation") or []
    location_name = locations[0].get("LocationName", "") if locations else ""
    city, state, _country, remote = _parse_location(location_name)

    schedules = desc.get("PositionSchedule") or []
    schedule = schedules[0].get("Name") if schedules else None

    summary = (
        (desc.get("UserArea") or {})
        .get("Details", {})
        .get("JobSummary", "")
    )

    return Job(
        id="pending",
        title=desc.get("PositionTitle", ""),
        employer=desc.get("OrganizationName", ""),
        sourceUrl=candidate.source_url,
        canonicalUrl=candidate.canonical_url,
        sourceType=SourceType.GOV,
        atsVendor=None,
        city=city,
        state=state,
        country="US",  # federal postings are US by definition
        locationLabel=location_name or None,
        remote=remote,
        employmentType=normalize_employment_type(schedule),
        salaryMin=sal_min,
        salaryMax=sal_max,
        description=_strip_html(summary),
        postedDate=_iso_date(desc.get("PublicationStartDate")),
        firstSeen=_FIRST_SEEN,
        trustScore=0,
    )


# ---------------------------------------------------------------------------
# Firecrawl extract fallback (Workday, iCIMS, SmartRecruiters, employer sites)
# ---------------------------------------------------------------------------

_EXTRACT_SCHEMA = {
    "type": "object",
    "properties": {
        "title": {"type": "string"},
        "employer": {"type": "string"},
        "location": {"type": "string"},
        "salary_min": {"type": "number"},
        "salary_max": {"type": "number"},
        "description": {"type": "string"},
        "posted_date": {"type": "string"},
        "remote": {"type": "boolean"},
    },
}


def _extract_via_firecrawl(candidate: Candidate) -> Job | None:
    if not config.FIRECRAWL_API_KEY or FirecrawlApp is None:
        log.warning("No Firecrawl key — skipping %s", candidate.canonical_url)
        return None
    fc = FirecrawlApp(api_key=config.FIRECRAWL_API_KEY)
    try:
        # firecrawl-py v4: kwargs directly, no params dict.
        result = fc.extract(
            urls=[candidate.canonical_url],
            prompt="Extract the job title, employer, location, salary range, and description.",
            schema=_EXTRACT_SCHEMA,
        )
        data = getattr(result, "data", None) or (result if isinstance(result, dict) else {})
        if not isinstance(data, dict):
            data = {}
    except Exception as exc:  # noqa: BLE001
        log.warning("Firecrawl extract %s failed: %s", candidate.canonical_url, exc)
        return None

    if not data.get("title"):
        return None

    location_text = data.get("location") or ""
    city, state, country, location_remote = _parse_location(location_text)
    return Job(
        id="pending",
        title=data.get("title", ""),
        employer=data.get("employer") or _employer_from_url(candidate.canonical_url or ""),
        sourceUrl=candidate.source_url,
        canonicalUrl=candidate.canonical_url,
        sourceType=candidate.source_type,
        atsVendor=candidate.ats_vendor,
        city=city,
        state=state,
        country=country,
        locationLabel=location_text or None,
        remote=bool(data.get("remote")) or location_remote,
        salaryMin=_safe_int(data.get("salary_min")),
        salaryMax=_safe_int(data.get("salary_max")),
        description=data.get("description") or "",
        postedDate=_iso_date(data.get("posted_date")),
        firstSeen=_FIRST_SEEN,
        trustScore=0,
    )


# ---------------------------------------------------------------------------
# Remote job boards (Remotive / Jobicy / Himalayas / Arbeitnow / RemoteOK)
# ---------------------------------------------------------------------------

def _extract_remoteboard(candidate: Candidate) -> Job | None:
    """Build a Job straight from the feed record captured at discovery.

    Remote boards return the full posting inline, so there is no second HTTP
    round trip — the payload IS the detail. Everything here is remote by
    construction; the location text is an *eligibility* region ("USA Only",
    "EMEA", "Worldwide"), which drives ``country`` when it names one.
    """
    rec = candidate.payload or {}
    title = rec.get("title") or candidate.raw_title or ""
    if not title:
        return None

    location_text = rec.get("location") or "Remote"
    _city, state, country, _remote = _parse_location(location_text)
    if country is None and _ELIGIBILITY_US_RE.search(location_text):
        country = "US"

    sal_min = _safe_int(rec.get("salary_min"))
    sal_max = _safe_int(rec.get("salary_max"))
    if sal_min is None and sal_max is None:
        sal_min, sal_max = _parse_salary_text(rec.get("salary_text") or "")

    return Job(
        id="pending",
        title=title,
        employer=rec.get("employer") or "Unknown",
        sourceUrl=candidate.source_url,
        canonicalUrl=candidate.canonical_url,
        sourceType=SourceType.BOARD,
        atsVendor=None,
        city=None,
        state=state,
        country=country,
        locationLabel=location_text,
        remote=True,
        employmentType=rec.get("employment_type"),
        salaryMin=sal_min,
        salaryMax=sal_max,
        description=_strip_html(rec.get("description") or ""),
        postedDate=_iso_date(rec.get("posted_date")),
        firstSeen=_FIRST_SEEN,
        trustScore=0,
    )


_ELIGIBILITY_US_RE = re.compile(r"\b(usa?|u\.s\.a?\.?|united states)\b", re.IGNORECASE)


# ---------------------------------------------------------------------------
<<<<<<< HEAD
# NeoGov (governmentjobs.com — discovery captured the JobPosting ld+json)
# ---------------------------------------------------------------------------

def _extract_neogov(candidate: Candidate) -> Job | None:
=======
# Adzuna (aggregator API — the New England surface)
# ---------------------------------------------------------------------------

def _extract_adzuna(candidate: Candidate) -> Job | None:
    """Build a Job from the Adzuna search record captured at discovery.

    The search response already carries title, employer, location, salary and
    description, so there is no second fetch and no metered call.

    ``source_type`` reflects how far the trace got: when discovery followed the
    redirect to a recognizable ATS or employer site, :mod:`resolve` will have
    upgraded it and this posting is as canonical as a board-native one. When
    the trace failed, it stays AGGREGATOR with a null canonicalUrl so the trust
    scorer marks it untraceable rather than quietly implying a verified source.
    """
>>>>>>> main
    rec = candidate.payload or {}
    title = rec.get("title") or candidate.raw_title or ""
    if not title:
        return None
<<<<<<< HEAD
    # "10 Park Plaza Suite 2150 Boston, MA" — normalize_location reads the
    # trailing "City, ST"; the region field breaks ties when it doesn't.
    location_text = ", ".join(
        p for p in (rec.get("locality"), rec.get("region")) if p
    )
    city, state, country, loc_remote = _parse_location(location_text)
    return Job(
        id="pending",
        title=title,
        employer=rec.get("org") or candidate.raw_snippet or "Public agency",
        sourceUrl=candidate.source_url,
        canonicalUrl=candidate.canonical_url,
        sourceType=SourceType.GOV,
        atsVendor="neogov",
        city=city,
        state=state,
        country=country or "US",
        locationLabel=location_text or None,
        remote=bool(rec.get("remote")) or loc_remote,
        employmentType=rec.get("employment_type"),
        salaryMin=_safe_int(rec.get("salary_min")),
        salaryMax=_safe_int(rec.get("salary_max")),
        description=_strip_html(rec.get("description") or ""),
        postedDate=_iso_date(rec.get("posted_date")),
        firstSeen=_FIRST_SEEN,
        trustScore=0,
    )


# ---------------------------------------------------------------------------
# Curated seeds (Indeed-MCP session sweeps, committed under pipeline/seeds/)
# ---------------------------------------------------------------------------

def _extract_seed(candidate: Candidate) -> Job | None:
    rec = candidate.payload or {}
    title = rec.get("title") or candidate.raw_title or ""
    if not title:
        return None
    location_text = rec.get("location") or ""
    city, state, country, loc_remote = _parse_location(location_text)
    return Job(
        id="pending",
        title=title,
        employer=rec.get("employer") or "Unknown",
        sourceUrl=candidate.source_url,
        canonicalUrl=candidate.canonical_url,
        sourceType=SourceType.BOARD,
        atsVendor=None,
=======

    location_text = adzuna.location_text(rec)
    city, state, country, remote = _parse_location(location_text)
    if country is None and state:
        country = "US"  # Adzuna is queried per-country; these are US searches.

    sal_min, sal_max = adzuna.salary(rec)

    return Job(
        id="pending",
        title=_strip_html(title),
        employer=adzuna.employer(rec) or "Unknown",
        sourceUrl=candidate.source_url,
        canonicalUrl=candidate.canonical_url,
        sourceType=candidate.source_type,
        atsVendor=candidate.ats_vendor if candidate.ats_vendor != "adzuna" else None,
>>>>>>> main
        city=city,
        state=state,
        country=country,
        locationLabel=location_text or None,
<<<<<<< HEAD
        remote=bool(rec.get("remote")) or loc_remote,
        employmentType=rec.get("employment_type"),
        salaryMin=_safe_int(rec.get("salary_min")),
        salaryMax=_safe_int(rec.get("salary_max")),
        description=rec.get("description") or "",
        postedDate=_iso_date(rec.get("posted_date")),
=======
        remote=remote,
        employmentType=adzuna.contract_type(rec),
        salaryMin=sal_min,
        salaryMax=sal_max,
        description=_strip_html(adzuna.description(rec)),
        postedDate=adzuna.posted_date(rec),
>>>>>>> main
        firstSeen=_FIRST_SEEN,
        trustScore=0,
    )


# ---------------------------------------------------------------------------
# BambooHR (public list + per-posting detail endpoint)
# ---------------------------------------------------------------------------

def _extract_via_bamboo(candidate: Candidate) -> Job | None:
    slug = candidate.ats_slug
    posting_id = candidate.ats_posting_id
    if not slug or not posting_id:
        return None
    postings = atsboards.fetch_board("bamboo", slug)
    match = next((p for p in postings if str(p.get("id")) == posting_id), None)
    if match is None:
        return None

    location_text = atsboards.posting_location("bamboo", match)
    city, state, country, remote = _parse_location(location_text)

    # Detail endpoint carries the description; the list does not. A failure
    # here degrades to an empty description rather than losing the job.
    description = ""
    try:
        resp = httpx.get(
            f"https://{slug}.bamboohr.com/careers/{posting_id}/detail",
            timeout=15,
            headers={"Accept": "application/json"},
        )
        resp.raise_for_status()
        opening = (resp.json().get("result") or {}).get("jobOpening") or {}
        description = _strip_html(opening.get("description") or "")
    except (httpx.HTTPError, ValueError):
        log.info("BambooHR detail unavailable for %s/%s", slug, posting_id)

    return Job(
        id="pending",
        title=atsboards.posting_title("bamboo", match),
        employer=atsboards.board_employer("bamboo", slug),
        sourceUrl=candidate.source_url,
        canonicalUrl=candidate.canonical_url,
        sourceType=SourceType.ATS,
        atsVendor="bamboo",
        city=city,
        state=state,
        country=country,
        locationLabel=location_text or None,
        remote=remote,
        employmentType=normalize_employment_type(match.get("employmentStatusLabel")),
        description=description,
        firstSeen=_FIRST_SEEN,
        trustScore=0,
    )


# ---------------------------------------------------------------------------
# Workday CXS (list captured at discovery + per-posting detail endpoint)
# ---------------------------------------------------------------------------

def _extract_via_workday(candidate: Candidate) -> Job | None:
    slug = candidate.ats_slug or ""
    parsed = atsboards.parse_workday_slug(slug)
    external_path = candidate.ats_posting_id
    if not parsed or not external_path:
        return None
    tenant, wdhost, site = parsed

    postings = atsboards.fetch_board("workday", slug)
    match = next(
        (p for p in postings if p.get("externalPath") == external_path), None
    )
    if match is None:
        return None

    location_text = atsboards.posting_location("workday", match)
    description = ""
    posted = None
    try:
        resp = httpx.get(
            f"https://{tenant}.{wdhost}.myworkdayjobs.com"
            f"/wday/cxs/{tenant}/{site}{external_path}",
            timeout=20,
            headers={"Accept": "application/json", "User-Agent": atsboards.USER_AGENT},
        )
        resp.raise_for_status()
        info = resp.json().get("jobPostingInfo") or {}
        description = _strip_html(info.get("jobDescription") or "")
        posted = _iso_date(info.get("startDate"))
        location_text = info.get("location") or location_text
    except (httpx.HTTPError, ValueError):
        log.info("Workday detail unavailable for %s%s", slug, external_path)

    city, state, country, remote = _parse_location(location_text)
    return Job(
        id="pending",
        title=atsboards.posting_title("workday", match),
        employer=atsboards.board_employer("workday", slug),
        sourceUrl=candidate.source_url,
        canonicalUrl=candidate.canonical_url,
        sourceType=SourceType.ATS,
        atsVendor="workday",
        city=city,
        state=state,
        country=country,
        locationLabel=location_text or None,
        remote=remote,
        description=description,
        postedDate=posted,
        firstSeen=_FIRST_SEEN,
        trustScore=0,
    )


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

_HTML_TAG_RE = re.compile(r"<[^>]+>")
_MULTI_WS_RE = re.compile(r"\s+")
_SALARY_RE = re.compile(r"\$\s?([\d,]+)\s*[–\-—to]+\s*\$?\s*([\d,]+)")


def _strip_html(text: str) -> str:
    """Flatten a posting body to plain text.

    Order matters. Greenhouse returns its ``content`` HTML-*escaped*
    ("&lt;p&gt;Hello&lt;/p&gt;"), so unescaping has to happen BEFORE tags are
    stripped: stripping first finds no literal tags to remove, and the later
    unescape then manufactures them, leaving "<h2>" visible in the UI.

    Unescaping again after the strip resolves entities that were nested inside
    the markup (``&amp;nbsp;`` -> ``&nbsp;`` -> a space). It is a no-op for
    vendors like Ashby that send unescaped HTML, so both shapes flatten
    correctly.
    """
    if not text:
        return ""
    cleaned = _HTML_TAG_RE.sub(" ", html.unescape(text))
    return _MULTI_WS_RE.sub(" ", html.unescape(cleaned)).strip()


def _iso_date(value: str | None) -> str | None:
    if not value:
        return None
    # Accept "2026-06-01", "2026-06-01T..." or similar
    m = re.match(r"(\d{4}-\d{2}-\d{2})", value)
    return m.group(1) if m else None


def _parse_location(text: str) -> tuple[str | None, str | None, str | None, bool]:
    """Best-effort ``(city, state, country, remote)`` from free-text location.

    The remote flag must be returned here, not re-derived downstream:
    ``pipeline._enrich`` rebuilds its location text from ``city``/``state``,
    which are both ``None`` for a posting located simply at "Remote". Dropping
    the flag at this point would make every remote Greenhouse/Lever job look
    like an unknown location and get cut by the New England scope filter.
    The country matters for the same reason in reverse: "Helsinki, Finland"
    has no US state, and without the country the scope filter could not tell
    an international on-site role (out) from an unknown location (kept).
    """
    from .geocode import normalize_location
    loc = normalize_location(text)
    state = loc.get("state")
    # Infer city from the comma-prefix when a region parsed correctly
    city: str | None = None
    if "," in text and (state or loc.get("country")):
        city = text.split(",")[0].strip() or None
    return city, state, loc.get("country"), bool(loc.get("remote"))


def _parse_salary_text(text: str) -> tuple[int | None, int | None]:
    """Extract a salary range from a free-text compensation description."""
    m = _SALARY_RE.search(text or "")
    if not m:
        return None, None
    try:
        lo = int(m.group(1).replace(",", ""))
        hi = int(m.group(2).replace(",", ""))
        return lo, hi
    except ValueError:
        return None, None


def _safe_int(value) -> int | None:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _employer_from_url(url: str) -> str:
    """Fallback: derive employer name from the domain (e.g. acme.com -> Acme)."""
    host = urlparse(url).netloc.lower().split(":")[0]
    # strip www / common ATS subdomains
    for prefix in ("www.", "jobs.", "careers.", "boards.", "job-boards."):
        if host.startswith(prefix):
            host = host[len(prefix):]
    # take the registered domain name (before first dot)
    name = host.split(".")[0].replace("-", " ")
    return name.title() if name else "Unknown"
