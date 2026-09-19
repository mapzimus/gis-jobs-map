"""Trace aggregator hits (Jooble & co.) to the employer's own posting.

Jooble's API is worth keeping — it is free and it names the employer, title
and location of postings the ATS registry has never heard of — but its
click-through links sit behind a Cloudflare challenge, so following them is
not an option. Instead every aggregator hit is a *question*: does this job
exist on a site we can read directly? Two answers, in order:

1. **Registry.** If the employer has a board in ``config.ATS_BOARDS`` the
   board enumeration already produced the direct row; the later semantic
   dedupe keeps that one. Nothing to do here.
2. **Web search.** One Programmable Search query for the exact title and
   employer; keep the first result on a host that is not itself an
   aggregator when its title matches. That URL becomes the candidate's
   ``canonical_url`` and the extractor reads the posting off that page.

Search queries come out of the shared daily budget, so New England-looking
rows go first and the pass stops at ``GOOGLE_CSE_MAX_MATCHES``.
"""

from __future__ import annotations

import logging
import re
from urllib.parse import urlparse

from rapidfuzz import fuzz

from . import config, freeapis, gsearch
from .models import Candidate, SourceType

log = logging.getLogger(__name__)

_NE_HINT_TOKENS = (
    "boston", "massachusetts", "cambridge", "worcester", "springfield",
    "salem", "providence", "hartford", "manchester", "burlington",
    "new england", "new hampshire", "rhode island", "connecticut", "vermont",
    "maine", "governmentjobs.com", "city of boston", "mapc", "ctps",
)

_TITLE_MATCH_THRESHOLD = 70


def looks_new_england(candidate: Candidate) -> bool:
    """Heuristic: title / snippet / payload location suggests a NE posting."""
    payload = candidate.payload or {}
    blob = " ".join(
        str(p) for p in (
            candidate.raw_title, candidate.raw_snippet, candidate.source_url,
            payload.get("location"), payload.get("employer"),
        ) if p
    ).lower()
    return any(tok in blob for tok in _NE_HINT_TOKENS)


def needs_direct_source(candidate: Candidate) -> bool:
    """Aggregator-only inline hits whose apply link is not a real source."""
    if candidate.ats_vendor not in freeapis.INLINE_VENDORS:
        return False
    if candidate.source_type != SourceType.AGGREGATOR:
        return False
    url = candidate.canonical_url or candidate.source_url
    return _is_aggregator_host(url)


def match_candidates(candidates: list[Candidate]) -> list[Candidate]:
    """Attach a direct ``canonical_url`` to aggregator hits where search finds one."""
    if not gsearch.enabled():
        return candidates
    budget = min(config.GOOGLE_CSE_MAX_MATCHES, gsearch.remaining())
    if budget <= 0:
        return candidates

    order = sorted(
        range(len(candidates)),
        key=lambda i: (0 if looks_new_england(candidates[i]) else 1, i),
    )
    out = list(candidates)
    matched = 0
    tried = 0
    for i in order:
        cand = out[i]
        if not needs_direct_source(cand):
            continue
        if tried >= budget:
            break
        tried += 1
        direct = find_direct_url(cand)
        if direct:
            out[i] = cand.model_copy(update={"canonical_url": direct})
            matched += 1
    if tried:
        log.info(
            "Direct-source matching: %d of %d aggregator rows traced (%d queries)",
            matched, tried, tried,
        )
    return out


def find_direct_url(candidate: Candidate) -> str | None:
    """One search for the exact posting; the first non-aggregator hit wins."""
    title = (candidate.raw_title or "").strip()
    employer = ((candidate.payload or {}).get("employer") or candidate.raw_snippet or "").strip()
    if not title or not employer or employer.lower() == "unknown":
        return None
    query = f'"{title}" "{employer}"'
    for result in gsearch.search(query, num=5):
        url = result.get("url") or ""
        if not url or _is_aggregator_host(url):
            continue
        if fuzz.partial_ratio(title.lower(), (result.get("title") or "").lower()) < _TITLE_MATCH_THRESHOLD:
            continue
        return url
    return None


_AGGREGATOR_EXTRA = {"jooble.org", "indeed.com", "linkedin.com", "glassdoor.com"}


def _is_aggregator_host(url: str) -> bool:
    host = (urlparse(url).hostname or "").lower()
    host = re.sub(r"^www\.", "", host)
    hosts = set(config.AGGREGATOR_HOSTS) | _AGGREGATOR_EXTRA
    return any(host == h or host.endswith("." + h) for h in hosts)
