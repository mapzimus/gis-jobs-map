"""Free / freemium job APIs beyond Adzuna.

Optional keyed sources (skip quietly when credentials are missing) plus
The Muse (no key). Each hit carries a normalized ``payload`` so extraction
needs no second fetch — same inline pattern as Adzuna / remote boards.

Signup (all have a free tier as of 2026):
  JSearch (RapidAPI)  https://rapidapi.com/letscrape-6bRBa3QguO5/api/jsearch
                      env: JSEARCH_API_KEY
  Jooble              https://jooble.org/api/about
                      env: JOOBLE_API_KEY
  Findwork            https://findwork.dev/developers/
                      env: FINDWORK_API_KEY  (500 req/mo)
  CareerOneStop       https://www.careeronestop.org/Developers/WebAPI/home.aspx
                      env: CAREERONESTOP_USER_ID + CAREERONESTOP_API_KEY
  The Muse            https://www.themuse.com/developers/api/v2  (no key)
"""

from __future__ import annotations

import logging
from concurrent.futures import ThreadPoolExecutor
from typing import Any
from urllib.parse import quote

import httpx

from . import config
from .classify import data_title_lacks_geo, is_relevant
from .models import Candidate, SourceType

log = logging.getLogger(__name__)

USER_AGENT = "gis-jobs-atlas/0.1 (+https://github.com/mapzimus/gis-jobs-map)"
_TIMEOUT = 45.0

# Vendors whose discovery payload is enough to build a Job (no second fetch).
# ``ravensroles`` lives in ravensroles.py but shares the same payload contract.
INLINE_VENDORS = frozenset(
    {
        "jsearch",
        "jooble",
        "findwork",
        "careeronestop",
        "themuse",
        "ravensroles",
        "apify_indeed",
        "apify_linkedin",
    }
)


def any_enabled() -> bool:
    """True when at least one free API can run (The Muse always can)."""
    return True


def status_lines() -> list[tuple[str, bool, str]]:
    """(name, configured, why) rows for ``gisjobs doctor``."""
    return [
        (
            "JSearch",
            bool(config.JSEARCH_API_KEY),
            "Google for Jobs aggregate (RapidAPI)",
        ),
        ("Jooble", bool(config.JOOBLE_API_KEY), "multi-board aggregator"),
        ("Findwork", bool(config.FINDWORK_API_KEY), "remote / tech roles"),
        (
            "CareerOneStop",
            bool(config.CAREERONESTOP_USER_ID and config.CAREERONESTOP_API_KEY),
            "USDOL job bank",
        ),
        ("The Muse", True, "always on (no key)"),
    ]


def discover_free_apis(limit: int) -> list[Candidate]:
    """Fan out across every configured free job API; gate + dedupe + cap."""
    if limit <= 0:
        return []

    tasks: list[tuple[str, Any]] = []
    if config.JSEARCH_API_KEY:
        tasks.append(("jsearch", _discover_jsearch))
    if config.JOOBLE_API_KEY:
        tasks.append(("jooble", _discover_jooble))
    if config.FINDWORK_API_KEY:
        tasks.append(("findwork", _discover_findwork))
    if config.CAREERONESTOP_USER_ID and config.CAREERONESTOP_API_KEY:
        tasks.append(("careeronestop", _discover_careeronestop))
    tasks.append(("themuse", _discover_themuse))

    with ThreadPoolExecutor(max_workers=min(5, len(tasks))) as pool:
        groups = list(pool.map(lambda item: item[1](), tasks))

    out: list[Candidate] = []
    seen: set[str] = set()
    for group in groups:
        for cand in group:
            key = cand.source_url.rstrip("/").split("?")[0].lower()
            if key in seen:
                continue
            seen.add(key)
            out.append(cand)

    log.info(
        "Free APIs: %d gated candidates across %d sources",
        len(out),
        len(tasks),
    )
    return out[:limit]


# ---------------------------------------------------------------------------
# Shared helpers
# ---------------------------------------------------------------------------


def _clean(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _is_remote_text(*parts: Any) -> bool:
    blob = " ".join(_clean(p) or "" for p in parts).lower()
    return any(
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
        )
    )


def _gate(title: str, description: str) -> bool:
    if not title:
        return False
    if not is_relevant(title, description):
        return False
    if data_title_lacks_geo(title, description):
        return False
    return True


def _candidate(
    *,
    vendor: str,
    url: str,
    title: str,
    employer: str | None,
    location: str | None,
    description: str | None,
    salary_min: float | None = None,
    salary_max: float | None = None,
    salary_text: str | None = None,
    posted: str | None = None,
    remote: bool = False,
    employment_type: str | None = None,
    via: str | None = None,
) -> Candidate | None:
    desc = (description or "")[:4000]
    if not _gate(title, desc):
        return None
    payload = {
        "title": title,
        "employer": employer or "Unknown",
        "location": location,
        "description": desc,
        "salary_min": salary_min,
        "salary_max": salary_max,
        "salary_text": salary_text,
        "posted": posted,
        "remote": remote or _is_remote_text(location, title, desc),
        "employment_type": employment_type,
        "vendor": vendor,
        # Which board the aggregator itself found the posting on (Jooble's
        # ``source``), so an unresolved row can at least say "via Indeed".
        "via": via,
    }
    return Candidate(
        source_url=url,
        source_type=SourceType.AGGREGATOR,
        ats_vendor=vendor,
        canonical_url=url,
        raw_title=title,
        raw_snippet=employer,
        payload=payload,
    )


def _client() -> httpx.Client:
    return httpx.Client(
        timeout=_TIMEOUT,
        follow_redirects=True,
        headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
    )


# ---------------------------------------------------------------------------
# JSearch (RapidAPI / Google for Jobs)
# ---------------------------------------------------------------------------


def _discover_jsearch() -> list[Candidate]:
    out: list[Candidate] = []
    seen: set[str] = set()
    headers = {
        "x-rapidapi-key": config.JSEARCH_API_KEY,
        "x-rapidapi-host": "jsearch.p.rapidapi.com",
        "Accept": "application/json",
        "User-Agent": USER_AGENT,
    }

    # US: base queries + NE location anchors.
    us_queries = list(config.JSEARCH_QUERIES[: config.JSEARCH_MAX_QUERIES])
    for loc in ("Massachusetts", "Boston, MA", "New Hampshire"):
        for q in config.JSEARCH_QUERIES[:6]:
            us_queries.append(f"{q} in {loc}")

    with _client() as client:
        for query in us_queries:
            for remote_only in (False, True):
                _jsearch_collect(
                    client, headers, seen, out,
                    query=query, country="us", remote_only=remote_only,
                )

        # International remote — same RapidAPI key, other Google-for-Jobs
        # countries. Remote-only so we don't pull London on-site office roles.
        intl_queries = config.JSEARCH_INTL_QUERIES[: config.JSEARCH_INTL_MAX_QUERIES]
        for country in config.JSEARCH_INTL_COUNTRIES:
            for query in intl_queries:
                _jsearch_collect(
                    client, headers, seen, out,
                    query=query, country=country, remote_only=True,
                )

    log.info("JSearch: %d gated hits", len(out))
    return out


def _jsearch_collect(
    client: httpx.Client,
    headers: dict[str, str],
    seen: set[str],
    out: list[Candidate],
    *,
    query: str,
    country: str,
    remote_only: bool,
) -> None:
    params: dict[str, Any] = {
        "query": query,
        "page": "1",
        "num_pages": "1",
        "country": country,
        "date_posted": "month",
    }
    if remote_only:
        params["remote_jobs_only"] = "true"
    try:
        resp = client.get(config.JSEARCH_BASE_URL, headers=headers, params=params)
        resp.raise_for_status()
        rows = resp.json().get("data") or []
    except Exception as exc:  # noqa: BLE001
        log.warning("JSearch failed (%s / %s): %s", country, query[:40], exc)
        return
    if not isinstance(rows, list):
        return
    for row in rows:
        if not isinstance(row, dict):
            continue
        title = _clean(row.get("job_title"))
        url = (
            _clean(row.get("job_apply_link"))
            or _clean(row.get("job_google_link"))
            or _clean(row.get("job_offer_link"))
        )
        if not title or not url or url in seen:
            continue
        loc_parts = [
            _clean(row.get("job_city")),
            _clean(row.get("job_state")),
            _clean(row.get("job_country")),
        ]
        loc = ", ".join(p for p in loc_parts if p) or _clean(row.get("job_location"))
        remote = bool(row.get("job_is_remote")) or remote_only
        sal_min = row.get("job_min_salary")
        sal_max = row.get("job_max_salary")
        try:
            sal_min_f = float(sal_min) if sal_min is not None else None
            sal_max_f = float(sal_max) if sal_max is not None else None
        except (TypeError, ValueError):
            sal_min_f = sal_max_f = None
        cand = _candidate(
            vendor="jsearch",
            url=url,
            title=title,
            employer=_clean(row.get("employer_name")),
            location=loc,
            description=_clean(row.get("job_description")),
            salary_min=sal_min_f,
            salary_max=sal_max_f,
            posted=_clean(row.get("job_posted_at_datetime_utc")),
            remote=remote,
            employment_type=_clean(row.get("job_employment_type")),
        )
        if cand:
            seen.add(url)
            out.append(cand)


# ---------------------------------------------------------------------------
# Jooble
# ---------------------------------------------------------------------------


def _discover_jooble() -> list[Candidate]:
    out: list[Candidate] = []
    seen: set[str] = set()
    endpoint = f"{config.JOOBLE_BASE_URL.rstrip('/')}/{config.JOOBLE_API_KEY}"
    locations = list(config.JOOBLE_LOCATIONS)

    with _client() as client:
        for keywords in config.JOOBLE_QUERIES[: config.JOOBLE_MAX_QUERIES]:
            for location in locations:
                body = {
                    "keywords": keywords,
                    "location": location,
                    "page": 1,
                    "resultonpage": 20,
                }
                try:
                    resp = client.post(endpoint, json=body)
                    resp.raise_for_status()
                    rows = resp.json().get("jobs") or []
                except Exception as exc:  # noqa: BLE001
                    log.warning("Jooble failed (%s): %s", keywords[:50], exc)
                    continue
                if not isinstance(rows, list):
                    continue
                for row in rows:
                    if not isinstance(row, dict):
                        continue
                    title = _clean(row.get("title"))
                    url = _clean(row.get("link"))
                    if not title or not url or url in seen:
                        continue
                    loc = _clean(row.get("location"))
                    # Intl location passes: keep remote-ish rows; US NE passes keep all gated.
                    intl_pass = location.lower() in {
                        "remote", "europe", "united kingdom", "canada",
                        "germany", "netherlands", "australia", "france",
                        "spain", "italy", "poland", "switzerland", "portugal",
                        "finland", "sweden", "asia", "india", "singapore",
                        "japan", "south korea", "philippines",
                        "united arab emirates", "worldwide",
                    }
                    remote = _is_remote_text(loc, row.get("type"), row.get("snippet"), location)
                    if intl_pass and not remote and location.lower() not in {
                        "remote", "worldwide", "europe", "asia",
                    }:
                        # Still keep if title/snippet say remote; else skip on-site abroad.
                        if not _is_remote_text(title, row.get("snippet")):
                            continue
                    cand = _candidate(
                        vendor="jooble",
                        url=url,
                        title=title,
                        employer=_clean(row.get("company")),
                        location=loc,
                        description=_clean(row.get("snippet")),
                        salary_text=_clean(row.get("salary")),
                        posted=_clean(row.get("updated")),
                        remote=remote or location.lower() == "remote",
                        employment_type=_clean(row.get("type")),
                        via=_clean(row.get("source")),
                    )
                    if cand:
                        seen.add(url)
                        out.append(cand)
    log.info("Jooble: %d gated hits", len(out))
    return out


# ---------------------------------------------------------------------------
# Findwork
# ---------------------------------------------------------------------------


def _discover_findwork() -> list[Candidate]:
    out: list[Candidate] = []
    seen: set[str] = set()
    headers = {
        "Authorization": f"Token {config.FINDWORK_API_KEY}",
        "User-Agent": USER_AGENT,
        "Accept": "application/json",
    }

    with _client() as client:
        for search in config.FINDWORK_QUERIES[: config.FINDWORK_MAX_QUERIES]:
            for params in (
                {"search": search, "remote": "true"},
                {"search": search, "location": "Boston"},
                {"search": search, "location": "Massachusetts"},
            ):
                try:
                    resp = client.get(
                        config.FINDWORK_BASE_URL, headers=headers, params=params
                    )
                    resp.raise_for_status()
                    rows = resp.json().get("results") or []
                except Exception as exc:  # noqa: BLE001
                    log.warning("Findwork failed (%s): %s", search[:50], exc)
                    continue
                if not isinstance(rows, list):
                    continue
                for row in rows:
                    if not isinstance(row, dict):
                        continue
                    title = _clean(row.get("role"))
                    url = _clean(row.get("url"))
                    if not title or not url or url in seen:
                        continue
                    company_obj = row.get("company")
                    employer = None
                    if isinstance(company_obj, dict):
                        employer = _clean(company_obj.get("name"))
                    elif isinstance(company_obj, str):
                        employer = _clean(company_obj)
                    loc = _clean(row.get("location"))
                    cand = _candidate(
                        vendor="findwork",
                        url=url,
                        title=title,
                        employer=employer,
                        location=loc,
                        description=_clean(row.get("text")),
                        posted=_clean(row.get("date_posted")),
                        remote=bool(row.get("remote")) or params.get("remote") == "true",
                    )
                    if cand:
                        seen.add(url)
                        out.append(cand)
    log.info("Findwork: %d gated hits", len(out))
    return out


# ---------------------------------------------------------------------------
# CareerOneStop (USDOL)
# ---------------------------------------------------------------------------


def _discover_careeronestop() -> list[Candidate]:
    out: list[Candidate] = []
    seen: set[str] = set()
    user_id = config.CAREERONESTOP_USER_ID
    headers = {
        "Authorization": f"Bearer {config.CAREERONESTOP_API_KEY}",
        "Accept": "application/json",
        "User-Agent": USER_AGENT,
    }
    locations = ("Massachusetts", "New Hampshire", "Rhode Island", "United States")

    with _client() as client:
        for keyword in config.CAREERONESTOP_QUERIES[: config.CAREERONESTOP_MAX_QUERIES]:
            for location in locations:
                # /v1/jobsearch/{userId}/{keyword}/{location}/{radius}/{sortColumns}/{sortOrder}/{startRow}/{pageSize}/{days}
                path = (
                    f"{config.CAREERONESTOP_BASE_URL.rstrip('/')}/"
                    f"{quote(user_id, safe='')}/"
                    f"{quote(keyword, safe='')}/"
                    f"{quote(location, safe='')}/"
                    f"0/0/0/0/25/30"
                )
                try:
                    resp = client.get(path, headers=headers)
                    resp.raise_for_status()
                    payload = resp.json()
                except Exception as exc:  # noqa: BLE001
                    log.warning(
                        "CareerOneStop failed (%s / %s): %s",
                        keyword[:40],
                        location,
                        exc,
                    )
                    continue
                rows = None
                if isinstance(payload, dict):
                    rows = (
                        payload.get("Jobs")
                        or payload.get("jobs")
                        or payload.get("JobList")
                    )
                if not isinstance(rows, list):
                    continue
                for row in rows:
                    if not isinstance(row, dict):
                        continue
                    title = _clean(row.get("JobTitle") or row.get("jobTitle"))
                    url = _clean(row.get("URL") or row.get("Url") or row.get("url"))
                    if not title or not url or url in seen:
                        continue
                    loc = _clean(row.get("Location") or row.get("location"))
                    if not loc:
                        city = _clean(row.get("City"))
                        state = _clean(row.get("State"))
                        loc = ", ".join(p for p in (city, state) if p) or None
                    cand = _candidate(
                        vendor="careeronestop",
                        url=url,
                        title=title,
                        employer=_clean(row.get("Company") or row.get("company")),
                        location=loc,
                        description=_clean(row.get("Description")),
                        salary_text=_clean(row.get("Salary") or row.get("salary")),
                        posted=_clean(
                            row.get("AccquisitionDate") or row.get("PostedDate")
                        ),
                        remote=_is_remote_text(loc, title),
                    )
                    if cand:
                        seen.add(url)
                        out.append(cand)
    log.info("CareerOneStop: %d gated hits", len(out))
    return out


# ---------------------------------------------------------------------------
# The Muse (no API key)
# ---------------------------------------------------------------------------


def _discover_themuse() -> list[Candidate]:
    out: list[Candidate] = []
    seen: set[str] = set()
    categories = (
        "Design and UX",
        "Data Science",
        "Software Engineer",
        "Science and Engineering",
    )

    with _client() as client:
        for category in categories:
            for page in (1, 2):
                params: list[tuple[str, str]] = [
                    ("page", str(page)),
                    ("category", category),
                ]
                try:
                    resp = client.get(config.THEMUSE_BASE_URL, params=params)
                    resp.raise_for_status()
                    rows = resp.json().get("results") or []
                except Exception as exc:  # noqa: BLE001
                    log.warning("The Muse failed (%s p%s): %s", category, page, exc)
                    continue
                if not isinstance(rows, list):
                    continue
                for row in rows:
                    if not isinstance(row, dict):
                        continue
                    title = _clean(row.get("name"))
                    refs = row.get("refs") if isinstance(row.get("refs"), dict) else {}
                    url = _clean(refs.get("landing_page")) if refs else None
                    if not url:
                        url = _clean(row.get("landing_page"))
                    if not title or not url or url in seen:
                        continue
                    company_obj = row.get("company")
                    employer = None
                    if isinstance(company_obj, dict):
                        employer = _clean(company_obj.get("name"))
                    locs = row.get("locations")
                    loc_parts: list[str] = []
                    if isinstance(locs, list):
                        for loc in locs:
                            if isinstance(loc, dict) and loc.get("name"):
                                loc_parts.append(str(loc["name"]))
                    loc = ", ".join(loc_parts) if loc_parts else None
                    cats = row.get("categories")
                    cat_blob = ""
                    if isinstance(cats, list):
                        cat_blob = " ".join(
                            str(c.get("name", "")) for c in cats if isinstance(c, dict)
                        )
                    desc = _clean(row.get("contents")) or cat_blob or None
                    cand = _candidate(
                        vendor="themuse",
                        url=url,
                        title=title,
                        employer=employer,
                        location=loc,
                        description=desc,
                        posted=_clean(row.get("publication_date")),
                        remote=_is_remote_text(loc, title, cat_blob),
                    )
                    if cand:
                        seen.add(url)
                        out.append(cand)

            # Boston-anchored pass (page 1 only).
            try:
                resp = client.get(
                    config.THEMUSE_BASE_URL,
                    params=[
                        ("page", "1"),
                        ("category", category),
                        ("location", "Boston, MA"),
                    ],
                )
                resp.raise_for_status()
                rows = resp.json().get("results") or []
            except Exception as exc:  # noqa: BLE001
                log.warning("The Muse Boston pass failed (%s): %s", category, exc)
                continue
            if not isinstance(rows, list):
                continue
            for row in rows:
                if not isinstance(row, dict):
                    continue
                title = _clean(row.get("name"))
                refs = row.get("refs") if isinstance(row.get("refs"), dict) else {}
                url = _clean(refs.get("landing_page")) if refs else None
                if not url:
                    url = _clean(row.get("landing_page"))
                if not title or not url or url in seen:
                    continue
                company_obj = row.get("company")
                employer = (
                    _clean(company_obj.get("name"))
                    if isinstance(company_obj, dict)
                    else None
                )
                locs = row.get("locations")
                loc_parts = []
                if isinstance(locs, list):
                    for loc in locs:
                        if isinstance(loc, dict) and loc.get("name"):
                            loc_parts.append(str(loc["name"]))
                loc = ", ".join(loc_parts) if loc_parts else "Boston, MA"
                cand = _candidate(
                    vendor="themuse",
                    url=url,
                    title=title,
                    employer=employer,
                    location=loc,
                    description=_clean(row.get("contents")),
                    posted=_clean(row.get("publication_date")),
                    remote=_is_remote_text(loc, title),
                )
                if cand:
                    seen.add(url)
                    out.append(cand)

    log.info("The Muse: %d gated hits", len(out))
    return out
