"""Tests for the curated-seed channel (Indeed-MCP sweeps -> pipeline)."""

from __future__ import annotations

import json
from datetime import date, timedelta

from gisjobs.extract import extract
from gisjobs.models import SourceType
from gisjobs.resolve import resolve
from gisjobs.seeds import discover_seeds


def _write(tmp_path, entries, name="test.json"):
    (tmp_path / name).write_text(json.dumps(entries), encoding="utf-8")
    return str(tmp_path)


def _entry(**overrides):
    base = {
        "title": "GIS Coordinator",
        "employer": "Town of Sandwich",
        "url": "https://to.indeed.com/abc123",
        "location": "Sandwich, MA",
        "salary_min": 68000,
        "salary_max": 72000,
        "employment_type": "full_time",
        "posted_date": "2026-07-22",
        "seeded_at": date.today().isoformat(),
        "source": "indeed-mcp",
    }
    base.update(overrides)
    return base


def test_seed_flows_to_a_located_ne_job(tmp_path):
    seeds_dir = _write(tmp_path, [_entry()])
    [cand] = discover_seeds(10, seeds_dir=seeds_dir)
    assert cand.ats_vendor == "seed"
    assert cand.source_type == SourceType.BOARD

    # resolve must NOT demote it to a bare aggregator hit just because the
    # URL is on indeed.com — the payload marks it as a captured record.
    [resolved] = resolve([cand])
    assert resolved.source_type == SourceType.BOARD
    assert resolved.canonical_url == cand.canonical_url

    job = extract(resolved)
    assert job is not None
    assert job.state == "MA" and job.remote is False
    assert job.lat is None  # geocoding happens in _enrich, not extract
    assert job.salary_min == 68000
    assert job.employer == "Town of Sandwich"


def test_stale_and_undated_seeds_are_dropped(tmp_path):
    old = (date.today() - timedelta(days=45)).isoformat()
    seeds_dir = _write(tmp_path, [
        _entry(url="https://x.test/1", seeded_at=old),
        _entry(url="https://x.test/2", seeded_at=None),
        _entry(url="https://x.test/3"),
    ])
    cands = discover_seeds(10, seeds_dir=seeds_dir)
    assert [c.source_url for c in cands] == ["https://x.test/3"]


def test_irrelevant_seed_titles_are_gated(tmp_path):
    seeds_dir = _write(tmp_path, [
        _entry(url="https://x.test/1", title="Dispatch Coordinator"),
        _entry(url="https://x.test/2", title="Bucket Operator"),
        _entry(url="https://x.test/3"),
    ])
    cands = discover_seeds(10, seeds_dir=seeds_dir)
    assert len(cands) == 1


def test_repo_seed_files_parse_and_survive_the_gate():
    """The committed seed files must stay loadable and lane-relevant.

    Staleness is deliberately disabled here: aging OUT of the corpus is
    correct behavior for the pipeline, but this test is about file validity
    and must not start failing 30 days after a sweep is committed.
    """
    from unittest.mock import patch
    from gisjobs import seeds as seeds_mod

    with patch.object(seeds_mod.config, "SEED_MAX_AGE_DAYS", 36500):
        cands = discover_seeds(50)  # default dir: pipeline/seeds/
    assert len(cands) >= 5, "committed Indeed sweep should survive the gate"
    titles = {c.raw_title for c in cands}
    assert "GIS Coordinator" in titles
