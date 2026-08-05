"""Curated seed listings: jobs found through session-side channels.

Indeed has no public API a CI pipeline may use — but its official MCP works
inside Claude sessions, and those sweeps keep finding exactly the New England
municipal/consultancy postings the automated surfaces can't reach (Town of
Sandwich, HMMH, Tetra Tech RI...). This module bridges the two worlds: a
sweep's curated finds are committed as ``pipeline/seeds/*.json`` and flow
through the normal pipeline — gated, scored, deduped — instead of living only
in a chat transcript.

Seed entries age out after ``config.SEED_MAX_AGE_DAYS`` so a stale file can't
keep a dead posting on the map; if the same job is later discovered by a
first-class source, dedupe keeps the more canonical record.

Entry shape (one JSON list per file)::

    {"title": ..., "employer": ..., "url": ..., "location": "Sandwich, MA",
     "salary_min": 68000, "salary_max": 72000, "employment_type": "full_time",
     "posted_date": "2026-07-22", "seeded_at": "2026-08-02",
     "source": "indeed-mcp", "notes": "optional"}
"""

from __future__ import annotations

import json
import logging
from datetime import date, timedelta
from pathlib import Path

from . import config
from .classify import is_relevant
from .models import Candidate, SourceType

log = logging.getLogger(__name__)


def discover_seeds(limit: int, seeds_dir: str | None = None) -> list[Candidate]:
    """Load every seeds/*.json, gate, age-filter, and emit Candidates."""
    if limit <= 0:
        return []
    directory = Path(seeds_dir or config.SEEDS_DIR)
    if not directory.is_dir():
        return []

    cutoff = date.today() - timedelta(days=config.SEED_MAX_AGE_DAYS)
    out: list[Candidate] = []
    seen: set[str] = set()
    stale = irrelevant = 0

    for path in sorted(directory.glob("*.json")):
        try:
            entries = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            log.warning("Seed file %s unreadable: %s", path.name, exc)
            continue
        if not isinstance(entries, list):
            continue
        for entry in entries:
            if not isinstance(entry, dict):
                continue
            url = entry.get("url")
            title = entry.get("title") or ""
            if not url or url in seen:
                continue
            if _is_stale(entry.get("seeded_at"), cutoff):
                stale += 1
                continue
            if not is_relevant(title, entry.get("description") or ""):
                irrelevant += 1
                continue
            seen.add(url)
            out.append(Candidate(
                source_url=url,
                source_type=SourceType.BOARD,
                ats_vendor="seed",
                canonical_url=url,
                raw_title=title,
                raw_snippet=entry.get("employer"),
                payload=entry,
            ))

    log.info(
        "Seeds: %d listings (%d stale skipped, %d gated out)",
        len(out), stale, irrelevant,
    )
    return out[:limit]


def _is_stale(seeded_at, cutoff: date) -> bool:
    """Undated seeds are treated as stale — the age-out must be enforceable."""
    try:
        return date.fromisoformat(str(seeded_at)[:10]) < cutoff
    except (TypeError, ValueError):
        return True
