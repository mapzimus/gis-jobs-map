"""Tests for canonical-source resolution + dedupe (PLAN.md "Verification" 2-3)."""

from __future__ import annotations

from gisjobs.models import Candidate, Job, SourceType
from gisjobs.resolve import canonicalize_url, dedupe_jobs, detect_ats, resolve


# --- detect_ats ----------------------------------------------------------------

def test_detect_known_ats_vendors():
    cases = {
        "https://boards.greenhouse.io/acmegeo/jobs/123": "greenhouse",
        "https://job-boards.greenhouse.io/acmegeo/jobs/9": "greenhouse",
        "https://jobs.lever.co/acmegeo/abc-def": "lever",
        "https://jobs.ashbyhq.com/acmegeo/some-id": "ashby",
        "https://acme.wd5.myworkdayjobs.com/en-US/careers/job/x": "workday",
        "https://careers-acme.icims.com/jobs/123/gis-analyst/job": "icims",
        "https://jobs.smartrecruiters.com/Acme/123-gis-analyst": "smartrecruiters",
    }
    for url, vendor in cases.items():
        assert detect_ats(url) == vendor, url


def test_detect_ats_negative():
    for url in (
        "https://www.indeed.com/viewjob?jk=abc",
        "https://acme.com/careers/gis-analyst",
        "https://notgreenhouse.io/x",
        "not a url",
    ):
        assert detect_ats(url) is None, url


# --- canonicalize_url ------------------------------------------------------------

def test_canonicalize_strips_tracking_params():
    url = "https://boards.greenhouse.io/acme/jobs/1?utm_source=indeed&gh_src=abc&t=2"
    assert canonicalize_url(url) == "https://boards.greenhouse.io/acme/jobs/1?t=2"


def test_canonicalize_normalizes_host_and_slash():
    assert (
        canonicalize_url("HTTPS://Boards.Greenhouse.io/acme/jobs/1/")
        == "https://boards.greenhouse.io/acme/jobs/1"
    )


# --- resolve ----------------------------------------------------------------------

def test_resolve_marks_ats_candidates_canonical():
    [c] = resolve([Candidate(source_url="https://jobs.lever.co/acme/123?utm_source=x")])
    assert c.source_type == SourceType.ATS
    assert c.ats_vendor == "lever"
    assert c.canonical_url == "https://jobs.lever.co/acme/123"


def test_resolve_marks_gov_canonical():
    [c] = resolve([Candidate(source_url="https://www.usajobs.gov/job/789")])
    assert c.source_type == SourceType.GOV
    assert c.canonical_url is not None


def test_resolve_classifies_aggregators_and_boards():
    agg, board = resolve([
        Candidate(source_url="https://www.indeed.com/viewjob?jk=1"),
        Candidate(source_url="https://www.gisjobs.com/listing/2"),
    ])
    assert agg.source_type == SourceType.AGGREGATOR
    assert agg.canonical_url is None
    assert board.source_type == SourceType.BOARD


def test_resolve_dedupes_by_canonical_url():
    cands = [
        Candidate(source_url="https://jobs.lever.co/acme/123?utm_source=indeed"),
        Candidate(source_url="https://jobs.lever.co/acme/123?utm_source=linkedin"),
        Candidate(source_url="https://jobs.lever.co/acme/456"),
    ]
    assert len(resolve(cands)) == 2


# --- dedupe_jobs -------------------------------------------------------------------

def _job(**overrides) -> Job:
    base = dict(
        id="x",
        title="GIS Analyst",
        employer="Acme Geo",
        sourceUrl="https://example.com",
        sourceType=SourceType.BOARD,
        firstSeen="2026-01-01T00:00:00Z",
        trustScore=50,
        state="CO",
    )
    base.update(overrides)
    return Job(**base)


def test_dedupe_keeps_most_canonical():
    """Same job on a board and on the employer's ATS -> exactly one survives."""
    board = _job(id="b", sourceUrl="https://www.gisjobs.com/listing/1")
    ats = _job(
        id="a",
        sourceType=SourceType.ATS,
        canonicalUrl="https://boards.greenhouse.io/acme/jobs/1",
    )
    survivors = dedupe_jobs([board, ats])
    assert len(survivors) == 1
    assert survivors[0].id == "a"


def test_dedupe_merges_fuzzy_variants():
    a = _job(id="1", employer="Acme Geo, Inc.", title="GIS Analyst II")
    b = _job(id="2", employer="Acme Geo", title="GIS Analyst II ")
    assert len(dedupe_jobs([a, b])) == 1


def test_dedupe_respects_state_boundaries():
    a = _job(id="1", state="CO")
    b = _job(id="2", state="UT")
    assert len(dedupe_jobs([a, b])) == 2


def test_dedupe_keeps_genuinely_different_titles():
    a = _job(id="1", title="GIS Analyst")
    b = _job(id="2", title="Remote Sensing Scientist")
    assert len(dedupe_jobs([a, b])) == 2
