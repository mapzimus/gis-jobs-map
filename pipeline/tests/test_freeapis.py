"""Tests for free / freemium job API discovery + inline extract."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from gisjobs import freeapis
from gisjobs.extract import _extract_freeapi
from gisjobs.models import Candidate, SourceType


def _resp(payload):
    r = MagicMock()
    r.raise_for_status = lambda: None
    r.json.return_value = payload
    return r


def test_inline_vendors_are_stable():
    assert "jsearch" in freeapis.INLINE_VENDORS
    assert "themuse" in freeapis.INLINE_VENDORS


def test_status_lines_reflect_keys():
    with patch.object(freeapis.config, "JSEARCH_API_KEY", "k"), \
         patch.object(freeapis.config, "JOOBLE_API_KEY", ""), \
         patch.object(freeapis.config, "FINDWORK_API_KEY", ""), \
         patch.object(freeapis.config, "CAREERONESTOP_USER_ID", ""), \
         patch.object(freeapis.config, "CAREERONESTOP_API_KEY", ""):
        rows = {name: ok for name, ok, _ in freeapis.status_lines()}
        assert rows["JSearch"] is True
        assert rows["Jooble"] is False
        assert rows["The Muse"] is True


def test_gate_drops_non_gis_data_titles():
    cand = freeapis._candidate(
        vendor="jsearch",
        url="https://example.com/jobs/1",
        title="Management and Program Analyst",
        employer="VHA",
        location="Boston, MA",
        description="Program analysis for hospital administration.",
    )
    assert cand is None


def test_gate_keeps_gis_analyst():
    cand = freeapis._candidate(
        vendor="jooble",
        url="https://example.com/jobs/gis",
        title="GIS Analyst",
        employer="City of Salem",
        location="Salem, MA",
        description="Maintain ArcGIS Online layers for the city.",
    )
    assert cand is not None
    assert cand.ats_vendor == "jooble"
    assert cand.payload["title"] == "GIS Analyst"


def test_extract_freeapi_builds_job():
    cand = Candidate(
        source_url="https://boards.greenhouse.io/acme/jobs/1",
        source_type=SourceType.AGGREGATOR,
        ats_vendor="jsearch",
        canonical_url="https://boards.greenhouse.io/acme/jobs/1",
        raw_title="GIS Specialist",
        payload={
            "title": "GIS Specialist",
            "employer": "Acme Maps",
            "location": "Boston, MA",
            "description": "ArcGIS Pro and Python.",
            "salary_min": 70000,
            "salary_max": 90000,
            "remote": False,
            "posted": "2026-07-01T00:00:00Z",
            "employment_type": "FULLTIME",
        },
    )
    job = _extract_freeapi(cand)
    assert job is not None
    assert job.title == "GIS Specialist"
    assert job.employer == "Acme Maps"
    assert job.state == "MA"
    assert job.salary_min == 70000
    assert job.ats_vendor == "jsearch"


def test_discover_themuse_parses_results():
    payload = {
        "results": [
            {
                "name": "Geospatial Data Engineer",
                "contents": "Build PostGIS pipelines for satellite imagery.",
                "publication_date": "2026-07-15T00:00:00Z",
                "refs": {"landing_page": "https://www.themuse.com/jobs/1"},
                "company": {"name": "Orbital Co"},
                "locations": [{"name": "Boston, MA"}],
                "categories": [{"name": "Data Science"}],
            },
            {
                "name": "Retail Associate",
                "contents": "Sell shoes.",
                "refs": {"landing_page": "https://www.themuse.com/jobs/2"},
                "company": {"name": "Mall Inc"},
                "locations": [{"name": "Remote"}],
                "categories": [{"name": "Retail"}],
            },
        ]
    }
    with patch("gisjobs.freeapis.httpx.Client") as Client:
        client = MagicMock()
        Client.return_value.__enter__.return_value = client
        client.get.return_value = _resp(payload)
        with patch.object(freeapis.config, "THEMUSE_BASE_URL", "https://themuse.test/jobs"):
            rows = freeapis._discover_themuse()
    titles = {c.raw_title for c in rows}
    assert "Geospatial Data Engineer" in titles
    assert "Retail Associate" not in titles


def test_discover_free_apis_respects_limit():
    fake = [
        Candidate(
            source_url=f"https://example.com/{i}",
            ats_vendor="themuse",
            canonical_url=f"https://example.com/{i}",
            raw_title="GIS Analyst",
            payload={"title": "GIS Analyst", "employer": "X", "location": "Remote",
                     "description": "gis", "remote": True},
        )
        for i in range(5)
    ]
    with patch.object(freeapis, "_discover_jsearch", return_value=[]), \
         patch.object(freeapis, "_discover_jooble", return_value=[]), \
         patch.object(freeapis, "_discover_findwork", return_value=[]), \
         patch.object(freeapis, "_discover_careeronestop", return_value=[]), \
         patch.object(freeapis, "_discover_themuse", return_value=fake), \
         patch.object(freeapis.config, "JSEARCH_API_KEY", ""), \
         patch.object(freeapis.config, "JOOBLE_API_KEY", ""), \
         patch.object(freeapis.config, "FINDWORK_API_KEY", ""), \
         patch.object(freeapis.config, "CAREERONESTOP_USER_ID", ""), \
         patch.object(freeapis.config, "CAREERONESTOP_API_KEY", ""):
        out = freeapis.discover_free_apis(3)
    assert len(out) == 3
