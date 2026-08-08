"""Tests for apifyjobs.py — mocked HTTP, no live Apify calls."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import httpx

from gisjobs.apifyjobs import (
    _candidate,
    _id,
    discover_apify_jobs,
    enabled,
)
from gisjobs.models import SourceType


SAMPLE_ITEMS = [
    {
        "title": "GIS Analyst",
        "company": "City of Boston",
        "url": "https://www.indeed.com/viewjob?jk=abc123",
        "location": "Boston, MA",
        "description": "Maintain ArcGIS Online layers for the city.",
        "salary": "$75,000 - $90,000 a year",
    },
    {
        "jobTitle": "Geospatial Analyst",
        "companyName": "Acme Remote",
        "jobUrl": "https://www.linkedin.com/jobs/view/999",
        "jobLocation": "Remote",
        "descriptionText": "Remote sensing optional; GIS required.",
    },
    {
        "title": "GIS Technician",
        "company": "City of Austin",
        "url": "https://www.indeed.com/viewjob?jk=tx1",
        "location": "Austin, TX",
        "description": "Municipal GIS support.",
    },
    {
        "title": "Receptionist",
        "company": "Town Hall",
        "url": "https://www.indeed.com/viewjob?jk=nope",
        "location": "Salem, MA",
        "description": "Front desk.",
    },
    {
        "title": "Research Scientist - Remote Sensing",
        "company": "Virginia Tech",
        "url": "https://www.linkedin.com/jobs/view/rs1",
        "location": "Blacksburg, VA",
        "description": "Remote sensing research on campus.",
    },
]


def test_id_normalizes_slash_to_tilde():
    assert _id("user/indeed-scraper") == "user~indeed-scraper"
    assert _id("user~indeed-scraper") == "user~indeed-scraper"


def test_candidate_keeps_ne_and_remote():
    ne = _candidate(SAMPLE_ITEMS[0], vendor="apify_indeed", platform="indeed")
    assert ne is not None
    assert ne.ats_vendor == "apify_indeed"
    assert ne.source_type == SourceType.AGGREGATOR
    assert "indeed.com" in ne.source_url

    remote = _candidate(SAMPLE_ITEMS[1], vendor="apify_linkedin", platform="linkedin")
    assert remote is not None
    assert remote.payload["remote"] is True


def test_candidate_drops_out_of_scope_and_irrelevant():
    assert _candidate(SAMPLE_ITEMS[2], vendor="apify_indeed", platform="indeed") is None
    assert _candidate(SAMPLE_ITEMS[3], vendor="apify_indeed", platform="indeed") is None
    # remote sensing discipline + VA on-site must not count as remote work
    assert _candidate(SAMPLE_ITEMS[4], vendor="apify_linkedin", platform="linkedin") is None


def test_enabled_requires_token_and_target():
    with patch("gisjobs.apifyjobs.config.APIFY_TOKEN", ""):
        with patch("gisjobs.apifyjobs.config.APIFY_INDEED_TASK", "t1"):
            assert enabled() is False
    with patch("gisjobs.apifyjobs.config.APIFY_TOKEN", "tok"):
        with patch("gisjobs.apifyjobs.config.APIFY_INDEED_TASK", ""):
            with patch("gisjobs.apifyjobs.config.APIFY_INDEED_ACTOR", ""):
                with patch("gisjobs.apifyjobs.config.APIFY_LINKEDIN_TASK", ""):
                    with patch("gisjobs.apifyjobs.config.APIFY_LINKEDIN_ACTOR", ""):
                        assert enabled() is False
    with patch("gisjobs.apifyjobs.config.APIFY_TOKEN", "tok"):
        with patch("gisjobs.apifyjobs.config.APIFY_INDEED_TASK", "task1"):
            assert enabled() is True


def test_discover_last_mode_reads_dataset():
    run_resp = MagicMock()
    run_resp.raise_for_status = MagicMock()
    run_resp.json.return_value = {"data": {"defaultDatasetId": "ds1", "status": "SUCCEEDED"}}

    items_resp = MagicMock()
    items_resp.raise_for_status = MagicMock()
    items_resp.json.return_value = SAMPLE_ITEMS

    client = MagicMock()
    client.__enter__.return_value = client
    client.__exit__.return_value = False
    client.get.side_effect = [run_resp, items_resp]

    with patch("gisjobs.apifyjobs.config.APIFY_TOKEN", "tok"):
        with patch("gisjobs.apifyjobs.config.APIFY_MODE", "last"):
            with patch("gisjobs.apifyjobs.config.APIFY_INDEED_TASK", "my~indeed"):
                with patch("gisjobs.apifyjobs.config.APIFY_LINKEDIN_TASK", ""):
                    with patch("gisjobs.apifyjobs.config.APIFY_INDEED_ACTOR", ""):
                        with patch("gisjobs.apifyjobs.config.APIFY_LINKEDIN_ACTOR", ""):
                            with patch("gisjobs.apifyjobs.config.APIFY_MAX_ITEMS", 50):
                                with patch("gisjobs.apifyjobs.httpx.Client", return_value=client):
                                    cands = discover_apify_jobs(50)

    titles = {c.raw_title for c in cands}
    assert "GIS Analyst" in titles
    assert "Receptionist" not in titles
    assert "GIS Technician" not in titles
    assert client.get.call_count == 2


def test_discover_empty_without_config():
    with patch("gisjobs.apifyjobs.config.APIFY_TOKEN", ""):
        assert discover_apify_jobs(10) == []


def test_discover_tolerates_http_errors():
    client = MagicMock()
    client.__enter__.return_value = client
    client.__exit__.return_value = False
    client.get.side_effect = httpx.HTTPStatusError(
        "nope",
        request=MagicMock(),
        response=MagicMock(status_code=401),
    )

    with patch("gisjobs.apifyjobs.config.APIFY_TOKEN", "tok"):
        with patch("gisjobs.apifyjobs.config.APIFY_MODE", "last"):
            with patch("gisjobs.apifyjobs.config.APIFY_INDEED_TASK", "t1"):
                with patch("gisjobs.apifyjobs.config.APIFY_LINKEDIN_TASK", ""):
                    with patch("gisjobs.apifyjobs.config.APIFY_INDEED_ACTOR", ""):
                        with patch("gisjobs.apifyjobs.config.APIFY_LINKEDIN_ACTOR", ""):
                            with patch("gisjobs.apifyjobs.httpx.Client", return_value=client):
                                assert discover_apify_jobs(10) == []
