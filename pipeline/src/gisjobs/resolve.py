"""Resolve candidates to their CANONICAL employer/ATS source, then dedupe.

Detect the ATS from the URL (``config.ATS_PATTERNS``), prefer its public JSON
API (``config.ATS_API_TEMPLATES``) over scraping, and merge near-duplicates
(``rapidfuzz``) keyed on normalized ``employer + title + state``, keeping the
most-canonical record. See PLAN.md -> "Canonical-source strategy".

Two dedupe layers:
  * :func:`resolve` — URL-level, on Candidates (same posting discovered twice
    with different tracking params collapses to one).
  * :func:`dedupe_jobs` — semantic, on extracted Jobs (same real job seen on a
    board AND on the employer's ATS keeps only the ATS record).
"""

from __future__ import annotations

import re
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

from rapidfuzz import fuzz

from . import freeapis
from .config import AGGREGATOR_HOSTS, ATS_PATTERNS, GIS_BOARD_HOSTS
from .models import Candidate, Job, SourceType

# Query params that identify the click, not the job.
_TRACKING_PARAMS_RE = re.compile(
    r"^(utm_|gh_src$|fbclid$|gclid$|ref$|refid$|source$|src$|trk$|trackingid$)",
    re.IGNORECASE,
)

# How "canonical" each source type is — dedupe survivors are picked by this.
_SOURCE_RANK = {
    SourceType.EMPLOYER: 5,
    SourceType.ATS: 4,
    SourceType.GOV: 3,
    SourceType.BOARD: 2,
    SourceType.AGGREGATOR: 1,
}

_FUZZY_THRESHOLD = 90  # token_sort_ratio on "employer title"

_LEGAL_SUFFIX_RE = re.compile(
    r"\b(incorporated|inc|llc|llp|ltd|corporation|corp|company|co|group)\b\.?",
)


def detect_ats(url: str) -> str | None:
    """Return the ATS vendor for a URL, or ``None`` (host vs. ATS_PATTERNS)."""
    host = _host(url)
    if not host:
        return None
    for pattern, vendor in ATS_PATTERNS.items():
        if host == pattern or host.endswith("." + pattern):
            return vendor
    return None


def canonicalize_url(url: str) -> str:
    """Normalize a URL for identity: lowercase scheme/host, drop tracking
    params and the trailing slash. Real query params are preserved."""
    parts = urlparse(url)
    query = urlencode(
        [(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True)
         if not _TRACKING_PARAMS_RE.match(k)]
    )
    return urlunparse((
        parts.scheme.lower(),
        parts.netloc.lower(),
        parts.path.rstrip("/"),
        parts.params,
        query,
        "",  # fragment never identifies a job
    ))


def resolve(candidates: list[Candidate]) -> list[Candidate]:
    """Attach canonical_url / source_type / ats_vendor and dedupe by URL."""
    out: list[Candidate] = []
    seen: set[str] = set()
    for cand in candidates:
        updates: dict = {}
        if cand.ats_slug and cand.ats_vendor:
            # Registry rows come straight off the employer's own board, so
            # they are canonical by construction whatever the host looks
            # like (a city HR page ends in .gov; a Jibe site is a custom
            # careers domain no pattern would recognize).
            url = cand.canonical_url or cand.source_url
            cand = cand.model_copy(update={
                "source_type": SourceType.ATS,
                "canonical_url": canonicalize_url(url),
            })
            key = cand.canonical_url
            if key in seen:
                continue
            seen.add(key)
            out.append(cand)
            continue
        # Adzuna / free-API hits are discovered at an aggregator (or apply)
        # link but already carry a full inline payload. Classify on the
        # canonical/apply URL for host typing, but KEEP the inline vendor so
        # extraction stays on the payload it already holds.
        inline = cand.ats_vendor in ({"adzuna"} | freeapis.INLINE_VENDORS)
        traced = cand.ats_vendor == "adzuna" and bool(cand.canonical_url)
        classify_url = cand.canonical_url if (traced or (
            inline and cand.canonical_url
        )) else cand.source_url

        vendor = detect_ats(classify_url)
        host = _host(classify_url)
        if vendor:
            updates = {
                "source_type": SourceType.ATS,
                # Inline hits keep their discovery vendor for payload extract.
                **({} if inline else {"ats_vendor": vendor}),
                "canonical_url": canonicalize_url(classify_url),
            }
        elif host.endswith(".gov"):
            updates = {
                "source_type": SourceType.GOV,
                "canonical_url": canonicalize_url(classify_url),
            }
        elif traced:
            # Traced to a real employer site that is not a known ATS — still a
            # genuine source, and a big step up from an aggregator link.
            updates = {
                "source_type": SourceType.EMPLOYER,
                "canonical_url": canonicalize_url(classify_url),
            }
        elif inline and cand.canonical_url:
            # Free-API apply links that aren't a known ATS — keep as aggregator
            # (or board) with the payload vendor intact.
            if _host_in(host, GIS_BOARD_HOSTS):
                updates = {
                    "source_type": SourceType.BOARD,
                    "canonical_url": canonicalize_url(classify_url),
                }
            elif _host_in(host, AGGREGATOR_HOSTS):
                # A Jooble / Indeed / LinkedIn apply link is where the job was
                # *seen*, not where it lives. An empty canonical_url is what
                # makes the trust scorer say "untraceable" and keeps the
                # verified count honest; :mod:`directsource` fills it in when
                # a search finds the employer's own page.
                updates = {
                    "source_type": SourceType.AGGREGATOR,
                    "canonical_url": None,
                }
            else:
                updates = {
                    "source_type": SourceType.EMPLOYER,
                    "canonical_url": canonicalize_url(classify_url),
                }
        elif _host_in(host, GIS_BOARD_HOSTS):
            updates = {"source_type": SourceType.BOARD}
        elif _host_in(host, AGGREGATOR_HOSTS):
            updates = {"source_type": SourceType.AGGREGATOR}

        cand = cand.model_copy(update=updates)
        key = cand.canonical_url or canonicalize_url(cand.source_url)
        if key in seen:
            continue
        seen.add(key)
        out.append(cand)
    return out


def dedupe_jobs(jobs: list[Job]) -> list[Job]:
    """One record per real job: fuzzy-match normalized ``employer + title``
    within the same state bucket; keep the most-canonical survivor."""
    ranked = sorted(jobs, key=_canonical_rank, reverse=True)
    kept: list[tuple[str | None, str, Job]] = []  # (state, normalized key, job)
    for job in ranked:
        key = _dedupe_key(job)
        duplicate = any(
            state == job.state
            and fuzz.token_sort_ratio(key, kept_key) >= _FUZZY_THRESHOLD
            for state, kept_key, _ in kept
        )
        if not duplicate:
            kept.append((job.state, key, job))
    # restore input order among survivors
    surviving_ids = {id(j) for _, _, j in kept}
    return [j for j in jobs if id(j) in surviving_ids]


def _canonical_rank(job: Job) -> tuple[int, int]:
    return (10 if job.canonical_url else 0, _SOURCE_RANK.get(job.source_type, 0))


def _dedupe_key(job: Job) -> str:
    employer = _LEGAL_SUFFIX_RE.sub(" ", job.employer.lower())
    text = f"{employer} {job.title.lower()}"
    text = re.sub(r"[^a-z0-9 ]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def _host(url: str) -> str:
    return urlparse(url).netloc.lower().split(":")[0]


def _host_in(host: str, domains: set[str]) -> bool:
    return any(host == d or host.endswith("." + d) for d in domains)
