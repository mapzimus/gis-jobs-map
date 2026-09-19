"""Google Programmable Search — the free replacement for Firecrawl ``search``.

The Custom Search JSON API allows 100 queries a day at no cost with a
Programmable Search Engine configured to search the whole web. That covers a
refresh's ``site:`` sweep (NeoGov, classic GIS boards) plus a slice of
direct-source matching for aggregator rows, so every query here is drawn
from one daily budget and the caller decides what deserves it.

Setup (both values are free):
  1. https://programmablesearchengine.google.com → new engine → "Search the
     entire web" → copy the Search engine ID  → ``GOOGLE_CSE_CX``
  2. https://developers.google.com/custom-search/v1/overview → Get a Key
     → ``GOOGLE_CSE_KEY``
"""

from __future__ import annotations

import logging

import httpx

from . import config

log = logging.getLogger(__name__)

ENDPOINT = "https://www.googleapis.com/customsearch/v1"
_TIMEOUT = 20.0

# Per-process budget. One refresh is one process, so this is the daily spend.
_used = 0
_exhausted = False


def enabled() -> bool:
    return bool(config.GOOGLE_CSE_KEY and config.GOOGLE_CSE_CX)


def remaining() -> int:
    if not enabled() or _exhausted:
        return 0
    return max(0, config.GOOGLE_CSE_MAX_QUERIES - _used)


def reset_budget() -> None:
    """Tests only: start a fresh day."""
    global _used, _exhausted
    _used = 0
    _exhausted = False


def status_lines() -> list[tuple[str, bool, str]]:
    return [("Google search", enabled(), "site: sweeps + direct-source matching (100/day free)")]


def search(query: str, *, num: int = 10) -> list[dict]:
    """Return ``[{url, title, description}]`` for one query, or ``[]``.

    Never raises. A quota response (429 / 403) marks the budget exhausted so
    the rest of the sweep stops immediately instead of failing query by query.
    """
    global _used, _exhausted
    if remaining() <= 0:
        return []
    _used += 1
    try:
        resp = httpx.get(
            ENDPOINT,
            params={
                "key": config.GOOGLE_CSE_KEY,
                "cx": config.GOOGLE_CSE_CX,
                "q": query,
                "num": max(1, min(10, num)),
            },
            timeout=_TIMEOUT,
        )
        if resp.status_code in (403, 429):
            _exhausted = True
            log.warning(
                "Google search quota exhausted after %d queries (HTTP %d)",
                _used, resp.status_code,
            )
            return []
        resp.raise_for_status()
        payload = resp.json()
    except (httpx.HTTPError, ValueError) as exc:
        log.warning("Google search %r failed: %s", query, exc)
        return []

    out: list[dict] = []
    for item in payload.get("items") or []:
        if not isinstance(item, dict) or not item.get("link"):
            continue
        out.append({
            "url": item["link"],
            "title": item.get("title") or "",
            "description": item.get("snippet") or "",
        })
    return out
