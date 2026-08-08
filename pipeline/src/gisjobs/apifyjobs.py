"""Apify LinkedIn / Indeed scrapers → discovery candidates.

Max runs Indeed + LinkedIn Actors (or saved Tasks) on Apify. This module
pulls their dataset items into the atlas.

Preferred setup (cheap + reliable for daily Actions refresh):
  1. Schedule the Indeed / LinkedIn scrapers in the Apify console.
  2. Set ``APIFY_TOKEN`` + ``APIFY_INDEED_TASK`` / ``APIFY_LINKEDIN_TASK``.
  3. Leave ``APIFY_MODE=last`` (default) — we read the latest SUCCEEDED run's
     dataset instead of starting a new scrape every refresh.

``APIFY_MODE=run`` starts a fresh Actor/Task run and waits (can burn minutes
and Apify compute units; use when you want on-demand scrapes).

Actor IDs also work when Tasks aren't set (``APIFY_INDEED_ACTOR`` /
``APIFY_LINKEDIN_ACTOR``). Input schemas differ by Actor — we send a small
common payload plus any JSON in ``APIFY_ACTOR_INPUT_JSON``.
"""

from __future__ import annotations

import json
import logging
import re
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Any
from urllib.parse import quote

import httpx

from . import config
from .classify import data_title_lacks_geo, is_relevant
from .geocode import normalize_location
from .models import Candidate, SourceType

log = logging.getLogger(__name__)

USER_AGENT = "gis-jobs-atlas/0.1 (+https://github.com/mapzimus/gis-jobs-map)"
_API = "https://api.apify.com/v2"
_TIMEOUT = 60.0
_RUN_POLL_S = 5.0

_REMOTE_WORK_RE = re.compile(
    r"(?i)(?<![\w-])(?:remote(?!\s*sensing)|work[\s-]?from[\s-]?home|wfh|"
    r"telework|telecommute)(?![\w-])"
)

# Common field aliases across popular Indeed / LinkedIn Apify Actors.
_TITLE_KEYS = ("title", "jobTitle", "job_title", "position", "name", "Title")
_URL_KEYS = (
    "url", "jobUrl", "job_url", "link", "applyUrl", "apply_url",
    "externalApplyLink", "jobLink", "Job Link", "viewJobLink",
)
_EMPLOYER_KEYS = (
    "company", "companyName", "company_name", "employer", "organization",
    "Company",
)
_LOCATION_KEYS = (
    "location", "jobLocation", "formattedLocation", "place", "city",
    "Location",
)
_DESC_KEYS = (
    "description", "descriptionText", "descriptionHtml", "jobDescription",
    "snippet", "text",
)
_SALARY_KEYS = ("salary", "salaryText", "salaryInfo", "compensation", "Pay")
_POSTED_KEYS = (
    "postedAt", "posted_at", "date", "publishedAt", "postedDate",
    "Posted Date", "datePosted",
)


def enabled() -> bool:
    """True when a token and at least one Indeed/LinkedIn target exist."""
    return bool(config.APIFY_TOKEN) and bool(_sources())


def status_lines() -> list[tuple[str, bool, str]]:
    """(name, configured, why) rows for ``gisjobs doctor``."""
    token = bool(config.APIFY_TOKEN)
    indeed = bool(config.APIFY_INDEED_TASK or config.APIFY_INDEED_ACTOR)
    linkedin = bool(config.APIFY_LINKEDIN_TASK or config.APIFY_LINKEDIN_ACTOR)
    mode = config.APIFY_MODE
    return [
        ("Apify token", token, "APIFY_TOKEN from console.apify.com → Settings → Integrations"),
        ("Apify Indeed", indeed and token, f"task/actor ({mode} mode)"),
        ("Apify LinkedIn", linkedin and token, f"task/actor ({mode} mode)"),
    ]


def discover_apify_jobs(limit: int) -> list[Candidate]:
    """Pull Indeed + LinkedIn items from Apify; gate + dedupe + cap."""
    if limit <= 0 or not enabled():
        return []

    sources = _sources()
    with ThreadPoolExecutor(max_workers=min(2, len(sources))) as pool:
        batches = list(pool.map(_fetch_source, sources))

    out: list[Candidate] = []
    seen: set[str] = set()
    for group in batches:
        for cand in group:
            key = cand.source_url.rstrip("/").split("?")[0].lower()
            if key in seen:
                continue
            seen.add(key)
            out.append(cand)

    log.info(
        "Apify: %d gated candidates across %d sources (mode=%s)",
        len(out),
        len(sources),
        config.APIFY_MODE,
    )
    return out[:limit]


def _sources() -> list[dict[str, str]]:
    """Configured scrape targets: platform + task or actor id."""
    out: list[dict[str, str]] = []
    if config.APIFY_INDEED_TASK or config.APIFY_INDEED_ACTOR:
        out.append({
            "platform": "indeed",
            "task": config.APIFY_INDEED_TASK,
            "actor": config.APIFY_INDEED_ACTOR,
            "vendor": "apify_indeed",
        })
    if config.APIFY_LINKEDIN_TASK or config.APIFY_LINKEDIN_ACTOR:
        out.append({
            "platform": "linkedin",
            "task": config.APIFY_LINKEDIN_TASK,
            "actor": config.APIFY_LINKEDIN_ACTOR,
            "vendor": "apify_linkedin",
        })
    return out


def _fetch_source(source: dict[str, str]) -> list[Candidate]:
    platform = source["platform"]
    vendor = source["vendor"]
    try:
        items = _load_items(source)
    except Exception as exc:  # noqa: BLE001
        log.warning("Apify %s failed: %s", platform, exc)
        return []

    keep: list[Candidate] = []
    for row in items:
        if not isinstance(row, dict):
            continue
        cand = _candidate(row, vendor=vendor, platform=platform)
        if cand is not None:
            keep.append(cand)
    log.info("Apify %s: %d gated of %d items", platform, len(keep), len(items))
    return keep


def _load_items(source: dict[str, str]) -> list[dict[str, Any]]:
    if config.APIFY_MODE == "run":
        return _run_and_fetch(source)
    return _fetch_last_dataset(source)


def _fetch_last_dataset(source: dict[str, str]) -> list[dict[str, Any]]:
    """Read items from the latest SUCCEEDED task/actor run (no new scrape)."""
    task = source.get("task") or ""
    actor = source.get("actor") or ""
    if task:
        path = f"/actor-tasks/{_id(task)}/runs/last"
    elif actor:
        path = f"/acts/{_id(actor)}/runs/last"
    else:
        return []

    data = _get_json(path, params={"status": "SUCCEEDED"})
    run = data.get("data") or data
    dataset_id = run.get("defaultDatasetId")
    if not dataset_id:
        log.warning(
            "Apify %s: no SUCCEEDED run with a dataset yet — "
            "run the scraper once in the Apify console, or set APIFY_MODE=run",
            source["platform"],
        )
        return []
    return _dataset_items(dataset_id)


def _run_and_fetch(source: dict[str, str]) -> list[dict[str, Any]]:
    """Start a task/actor run, poll until done, return dataset items."""
    task = source.get("task") or ""
    actor = source.get("actor") or ""
    payload = _run_input(source["platform"])
    if task:
        start_path = f"/actor-tasks/{_id(task)}/runs"
    elif actor:
        start_path = f"/acts/{_id(actor)}/runs"
    else:
        return []

    started = _post_json(
        start_path,
        json_body=payload,
        params={"waitForFinish": 0, "timeout": int(config.APIFY_RUN_TIMEOUT_S)},
    )
    run = started.get("data") or started
    run_id = run.get("id")
    if not run_id:
        raise RuntimeError(f"Apify start returned no run id: {started!r}"[:200])

    deadline = time.monotonic() + float(config.APIFY_RUN_TIMEOUT_S)
    status = (run.get("status") or "").upper()
    while status in ("READY", "RUNNING", "TIMING-OUT", ""):
        if time.monotonic() >= deadline:
            raise TimeoutError(
                f"Apify {source['platform']} run {run_id} still {status} "
                f"after {config.APIFY_RUN_TIMEOUT_S}s"
            )
        time.sleep(_RUN_POLL_S)
        info = _get_json(f"/actor-runs/{run_id}")
        run = info.get("data") or info
        status = (run.get("status") or "").upper()

    if status != "SUCCEEDED":
        raise RuntimeError(f"Apify {source['platform']} run ended {status}")

    dataset_id = run.get("defaultDatasetId")
    if not dataset_id:
        return []
    return _dataset_items(dataset_id)


def _run_input(platform: str) -> dict[str, Any]:
    """Best-effort Actor input. Tasks usually ignore this (saved input wins)."""
    base: dict[str, Any] = {}
    if config.APIFY_ACTOR_INPUT_JSON:
        try:
            parsed = json.loads(config.APIFY_ACTOR_INPUT_JSON)
            if isinstance(parsed, dict):
                base.update(parsed)
        except json.JSONDecodeError as exc:
            log.warning("APIFY_ACTOR_INPUT_JSON is not valid JSON: %s", exc)

    queries = list(config.APIFY_SEARCH_QUERIES)
    locations = list(config.APIFY_SEARCH_LOCATIONS)
    # Spread common schema keys used by popular LinkedIn/Indeed Actors.
    base.setdefault("queries", queries)
    base.setdefault("searchQueries", queries)
    base.setdefault("query", queries[0] if queries else "GIS")
    base.setdefault("keyword", queries[0] if queries else "GIS")
    base.setdefault("keywords", queries)
    base.setdefault("position", queries[0] if queries else "GIS")
    base.setdefault("location", locations[0] if locations else "Massachusetts")
    base.setdefault("locations", locations)
    base.setdefault("maxItems", config.APIFY_MAX_ITEMS)
    base.setdefault("maxResults", config.APIFY_MAX_ITEMS)
    base.setdefault("maxConcurrency", 1)
    if platform == "indeed":
        base.setdefault("sources", ["indeed"])
        base.setdefault("country", "US")
    elif platform == "linkedin":
        base.setdefault("sources", ["linkedin"])
    return base


def _dataset_items(dataset_id: str) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    offset = 0
    limit = min(250, max(1, config.APIFY_MAX_ITEMS))
    while len(items) < config.APIFY_MAX_ITEMS:
        batch_limit = min(limit, config.APIFY_MAX_ITEMS - len(items))
        data = _get_json(
            f"/datasets/{dataset_id}/items",
            params={
                "format": "json",
                "clean": 1,
                "offset": offset,
                "limit": batch_limit,
            },
            wrap=False,
        )
        if not isinstance(data, list) or not data:
            break
        items.extend(row for row in data if isinstance(row, dict))
        if len(data) < batch_limit:
            break
        offset += len(data)
    return items[: config.APIFY_MAX_ITEMS]


def _candidate(row: dict[str, Any], *, vendor: str, platform: str) -> Candidate | None:
    title = _first_str(row, _TITLE_KEYS)
    url = _first_url(row)
    if not title or not url:
        return None

    employer = _first_str(row, _EMPLOYER_KEYS)
    location = _first_str(row, _LOCATION_KEYS)
    description = _first_str(row, _DESC_KEYS) or ""
    salary_text = _first_str(row, _SALARY_KEYS)
    posted = _first_str(row, _POSTED_KEYS)

    desc = (description or "")[:4000]
    gate_blob = desc or " · ".join(p for p in (platform, location, employer) if p)
    if not is_relevant(title, gate_blob):
        return None
    if data_title_lacks_geo(title, gate_blob):
        return None

    loc = normalize_location(location or "")
    remote = bool(loc.get("remote")) or bool(_REMOTE_WORK_RE.search(
        " ".join(p for p in (location, title, desc[:500]) if p)
    ))
    state = (loc.get("state") or "").upper() or None
    in_ne = bool(state and state in config.NEW_ENGLAND_STATES)
    # Keep NE on-site + remote; drop clear out-of-scope on-site elsewhere.
    if location and not in_ne and not remote and state and state not in config.NEW_ENGLAND_STATES:
        return None

    payload = {
        "title": title,
        "employer": employer or "Unknown",
        "location": location,
        "description": desc,
        "salary_min": None,
        "salary_max": None,
        "salary_text": salary_text,
        "posted": posted,
        "remote": remote,
        "employment_type": _first_str(row, ("employmentType", "jobType", "contractType")),
        "vendor": vendor,
        "platform": platform,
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


def _first_str(row: dict[str, Any], keys: tuple[str, ...]) -> str | None:
    for key in keys:
        val = row.get(key)
        if val is None:
            continue
        if isinstance(val, dict):
            # e.g. {"text": "Boston, MA"} or company objects
            for sub in ("text", "name", "label", "title", "displayValue"):
                inner = val.get(sub)
                if inner is not None and str(inner).strip():
                    return str(inner).strip()
            continue
        if isinstance(val, list) and val:
            val = val[0]
            if isinstance(val, dict):
                continue
        text = str(val).strip()
        if text and text.lower() not in ("none", "null", "n/a"):
            return text
    return None


def _first_url(row: dict[str, Any]) -> str | None:
    for key in _URL_KEYS:
        val = row.get(key)
        if not val:
            continue
        text = str(val).strip()
        if text.startswith(("http://", "https://")):
            return text.split("#")[0]
    return None


def _id(raw: str) -> str:
    """Apify URL ids use ``user~name`` (tilde), not slash."""
    text = (raw or "").strip()
    if "/" in text and "~" not in text:
        text = text.replace("/", "~", 1)
    return quote(text, safe="~._-")


def _headers() -> dict[str, str]:
    return {
        "Authorization": f"Bearer {config.APIFY_TOKEN}",
        "User-Agent": USER_AGENT,
        "Accept": "application/json",
    }


def _get_json(
    path: str,
    *,
    params: dict[str, Any] | None = None,
    wrap: bool = True,
) -> Any:
    url = f"{_API}{path}"
    with httpx.Client(timeout=_TIMEOUT, follow_redirects=True, headers=_headers()) as client:
        resp = client.get(url, params=params or {})
        resp.raise_for_status()
        data = resp.json()
    return data if wrap else data


def _post_json(
    path: str,
    *,
    json_body: dict[str, Any],
    params: dict[str, Any] | None = None,
) -> Any:
    url = f"{_API}{path}"
    with httpx.Client(timeout=_TIMEOUT, follow_redirects=True, headers=_headers()) as client:
        resp = client.post(url, params=params or {}, json=json_body)
        resp.raise_for_status()
        return resp.json()
