"""Tests for the exported data contract (jobs.json + meta.json) and job ids."""

from __future__ import annotations

import json

from gisjobs.export import export
from gisjobs.models import Job, SourceType, make_job_id


def _job(**overrides) -> Job:
    base = dict(
        id="x",
        title="GIS Analyst",
        employer="Acme Geo",
        sourceUrl="https://example.com",
        sourceType=SourceType.ATS,
        canonicalUrl="https://boards.greenhouse.io/acme/jobs/1",
        firstSeen="2026-01-01T00:00:00Z",
        trustScore=80,
        state="CO",
    )
    base.update(overrides)
    return Job(**base)


def test_export_writes_camelcase_contract(tmp_path):
    jobs_path = tmp_path / "data" / "jobs.json"   # parent dir doesn't exist yet
    meta_path = tmp_path / "data" / "meta.json"
    export([_job()], str(jobs_path), str(meta_path))

    [record] = json.loads(jobs_path.read_text())
    # camelCase keys per docs/data-contract.md — the web app reads these
    assert record["canonicalUrl"] == "https://boards.greenhouse.io/acme/jobs/1"
    assert record["sourceType"] == "ats"
    assert record["trustScore"] == 80
    assert "canonical_url" not in record


def test_export_meta_shape(tmp_path):
    jobs = [
        _job(id="1", state="CO"),
        _job(id="2", state="CO"),
        _job(id="3", state="MA", canonicalUrl=None, sourceType=SourceType.AGGREGATOR),
        _job(id="4", state=None, remote=True),
    ]
    jobs_path, meta_path = tmp_path / "jobs.json", tmp_path / "meta.json"
    export(jobs, str(jobs_path), str(meta_path))

    meta = json.loads(meta_path.read_text())
    assert meta["total"] == 4
    assert meta["byState"] == {"CO": 2, "MA": 1}
    assert meta["verifiedPct"] == 75.0  # 3 of 4 have a canonical url
    assert meta["remoteCount"] == 1
    assert meta["scope"] == "new_england_plus_remote_worldwide"
    assert "lastRefresh" in meta
    assert "byApplyStatus" in meta


def test_export_empty_list(tmp_path):
    jobs_path, meta_path = tmp_path / "jobs.json", tmp_path / "meta.json"
    export([], str(jobs_path), str(meta_path))
    assert json.loads(jobs_path.read_text()) == []
    meta = json.loads(meta_path.read_text())
    assert meta["total"] == 0
    assert meta["verifiedPct"] == 0.0


def test_make_job_id_prefers_canonical_url():
    a = make_job_id("https://boards.greenhouse.io/acme/jobs/1", "Acme", "GIS Analyst", "CO")
    b = make_job_id("https://boards.greenhouse.io/acme/jobs/1", "Other", "Other title", None)
    assert a == b  # canonical url alone determines identity
    assert len(a) == 12


def test_make_job_id_fallback_is_stable_and_distinct():
    a = make_job_id(None, "Acme Geo", "GIS Analyst", "CO")
    b = make_job_id(None, "Acme Geo", "GIS Analyst", "CO")
    c = make_job_id(None, "Acme Geo", "GIS Analyst", "UT")
    assert a == b
    assert a != c
