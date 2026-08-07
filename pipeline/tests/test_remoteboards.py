"""Tests for remoteboards.py — feed normalization and gating, no network.

Fixture records mirror the LIVE field names captured on 2026-08-02; if a
provider renames a field, updating the fixture here is the contract change.
"""

from __future__ import annotations

from unittest.mock import patch

from gisjobs import remoteboards
from gisjobs.models import SourceType
from gisjobs.remoteboards import (
    _normalize,
    discover_remote_boards,
    normalize_employment_type,
)

REMOTIVE_JOB = {
    "title": "GIS Analyst",
    "company_name": "Atlas Co",
    "url": "https://remotive.com/remote-jobs/software-dev/gis-analyst-123",
    "candidate_required_location": "USA Only",
    "description": "<p>Build maps with QGIS and PostGIS.</p>",
    "salary": "$70,000 - $90,000",
    "job_type": "full_time",
    "publication_date": "2026-07-20T08:00:00",
}

JOBICY_JOB = {
    "jobTitle": "Remote Sensing Specialist",
    "companyName": "OrbitalWorks",
    "url": "https://jobicy.com/jobs/remote-sensing-specialist",
    "jobGeo": "Anywhere",
    "jobType": ["contract"],
    "jobDescription": "Analyze satellite imagery time series.",
    "pubDate": "2026-07-28 10:00:00",
}

HIMALAYAS_JOB = {
    "title": "Cartographer",
    "companyName": "MapWorks",
    "guid": "https://himalayas.app/companies/mapworks/jobs/cartographer",
    "applicationLink": "https://mapworks.example/apply",
    "locationRestrictions": ["United States", "Canada"],
    "description": "Design basemaps and atlases.",
    "employmentType": "Full Time",
    "minSalary": 80000,
    "maxSalary": 95000,
    "salaryPeriod": "yearly",
    "pubDate": 1785000000,
}

ARBEITNOW_IRRELEVANT = {
    "title": "Backend Engineer",
    "company_name": "Beispiel GmbH",
    "url": "https://www.arbeitnow.com/jobs/beispiel/backend-engineer",
    "location": "Berlin",
    "remote": True,
    "description": "Go and Postgres.",
    "job_types": ["full_time"],
    "created_at": 1785000000,
}

REMOTEOK_LEGAL_NOTICE = {"legal": "API Terms of Service: link back ..."}
REMOTEOK_JOB = {
    "position": "Geospatial Data Engineer",
    "company": "TerraFlow",
    "url": "https://remoteok.com/remote-jobs/999-geospatial-data-engineer",
    "location": "Worldwide",
    "description": "Pipelines over satellite imagery and GIS layers.",
    "salary_min": 90000,
    "salary_max": 120000,
    "tags": ["geospatial", "contract"],
    "date": "2026-07-30T00:00:00+00:00",
}


# --- Normalization: exact live field names ------------------------------------

def test_remotive_normalization():
    [rec] = _normalize("remotive", {"jobs": [REMOTIVE_JOB]})
    assert rec["title"] == "GIS Analyst"
    assert rec["employer"] == "Atlas Co"
    assert rec["location"] == "USA Only"
    assert rec["employment_type"] == "full_time"
    assert rec["posted_date"] == "2026-07-20"
    assert rec["salary_text"] == "$70,000 - $90,000"


def test_jobicy_normalization_takes_first_job_type():
    [rec] = _normalize("jobicy", {"jobs": [JOBICY_JOB]})
    assert rec["employment_type"] == "contract"
    assert rec["location"] == "Anywhere"
    assert rec["posted_date"] == "2026-07-28"


def test_himalayas_normalization_joins_location_restrictions():
    [rec] = _normalize("himalayas", {"jobs": [HIMALAYAS_JOB]})
    assert rec["location"] == "United States, Canada"
    assert rec["salary_min"] == 80000
    assert rec["employment_type"] == "full_time"
    assert rec["url"].startswith("https://himalayas.app/")


def test_himalayas_hourly_salaries_are_dropped():
    """$80/hour must not be exported as an $80/year salary."""
    hourly = {**HIMALAYAS_JOB, "salaryPeriod": "hourly", "minSalary": 80, "maxSalary": 120}
    [rec] = _normalize("himalayas", {"jobs": [hourly]})
    assert rec["salary_min"] is None and rec["salary_max"] is None


def test_remoteok_skips_the_legal_notice_element():
    recs = _normalize("remoteok", [REMOTEOK_LEGAL_NOTICE, REMOTEOK_JOB])
    assert len(recs) == 1
    assert recs[0]["title"] == "Geospatial Data Engineer"
    assert recs[0]["employment_type"] == "contract"  # from tags


def test_arbeitnow_survives_dict_job_types():
    """Regression: live Arbeitnow returned job_types as a dict → KeyError 0
    aborted the whole GitHub Actions refresh (2026-08-05 / 08-06)."""
    job = {
        **ARBEITNOW_IRRELEVANT,
        "title": "GIS Analyst",
        "description": "QGIS and PostGIS mapping for a remote team.",
        "job_types": {"0": "full_time"},
    }
    [rec] = _normalize("arbeitnow", {"data": [job]})
    assert rec["title"] == "GIS Analyst"
    assert rec["employment_type"] == "full_time"


# --- Gating -------------------------------------------------------------------

def _sources(*sources):
    return patch.object(remoteboards.config, "REMOTE_BOARD_SOURCES", list(sources))


def _payload(payload):
    class _Resp:
        def raise_for_status(self):
            return None

        def json(self):
            return payload

    return _Resp()


def test_firehose_feeds_demand_a_geospatial_signal():
    """Arbeitnow's Berlin backend job must not enter a GIS hunt."""
    src = {"provider": "arbeitnow", "gate": "geo", "url": "https://x.test/api"}
    with _sources(src), patch.object(
        remoteboards.httpx, "get",
        return_value=_payload({"data": [ARBEITNOW_IRRELEVANT]}),
    ):
        assert discover_remote_boards(10) == []


def test_query_filtered_feeds_pass_relevant_candidates():
    src = {"provider": "remotive", "gate": "relevant", "url": "https://x.test/api"}
    with _sources(src), patch.object(
        remoteboards.httpx, "get",
        return_value=_payload({"jobs": [REMOTIVE_JOB]}),
    ):
        [cand] = discover_remote_boards(10)
    assert cand.source_type == SourceType.BOARD
    assert cand.ats_vendor == "remoteboard"
    assert cand.canonical_url == cand.source_url
    assert cand.payload["employment_type"] == "full_time"


def test_discover_remote_boards_dedupes_across_feeds():
    a = {"provider": "remotive", "gate": "relevant", "url": "https://a.test"}
    b = {"provider": "remotive", "gate": "relevant", "url": "https://b.test"}
    with _sources(a, b), patch.object(
        remoteboards.httpx, "get",
        return_value=_payload({"jobs": [REMOTIVE_JOB]}),
    ):
        cands = discover_remote_boards(10)
    assert len(cands) == 1


# --- Shared employment-type vocabulary ----------------------------------------

def test_normalize_employment_type_spellings():
    assert normalize_employment_type("FullTime") == "full_time"
    assert normalize_employment_type("Full-time") == "full_time"
    assert normalize_employment_type("contractor") == "contract"
    assert normalize_employment_type("Sabbatical") is None
    assert normalize_employment_type(None) is None
