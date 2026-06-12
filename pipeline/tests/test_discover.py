"""Tests for discover.py — mocked HTTP, no real API calls."""

from __future__ import annotations

import json
from unittest.mock import MagicMock, patch

import pytest

from gisjobs.discover import (
    _candidates_from_firecrawl_results,
    _candidates_from_usajobs,
    discover,
)
from gisjobs.models import SourceType


# --- _candidates_from_usajobs ------------------------------------------------

USAJOBS_RESPONSE = {
    "SearchResult": {
        "SearchResultItems": [
            {
                "MatchedObjectDescriptor": {
                    "PositionTitle": "GIS Analyst",
                    "OrganizationName": "U.S. Army Corps of Engineers",
                    "PositionURI": "https://www.usajobs.gov/job/123456",
                    "PositionID": "123456",
                }
            },
            {
                "MatchedObjectDescriptor": {
                    "PositionTitle": "Cartographer",
                    "OrganizationName": "USGS",
                    "PositionURI": "https://www.usajobs.gov/job/789",
                    "PositionID": "789",
                }
            },
        ]
    }
}


def test_usajobs_returns_gov_candidates():
    cands = _candidates_from_usajobs(USAJOBS_RESPONSE)
    assert len(cands) == 2
    for c in cands:
        assert c.source_type == SourceType.GOV
        assert "usajobs.gov" in c.source_url


def test_usajobs_strips_empty_results():
    cands = _candidates_from_usajobs({"SearchResult": {"SearchResultItems": []}})
    assert cands == []


def test_usajobs_handles_missing_key():
    cands = _candidates_from_usajobs({})
    assert cands == []


# --- _candidates_from_firecrawl_results --------------------------------------

FIRECRAWL_RESULTS = [
    {
        "url": "https://boards.greenhouse.io/esri/jobs/1001",
        "title": "GIS Analyst at Esri",
        "description": "Redlands, CA — GIS role at Esri",
    },
    {
        "url": "https://www.linkedin.com/jobs/view/2002",
        "title": "Remote Sensing Scientist",
        "description": "Planet — Remote",
    },
    # Missing url — should be skipped
    {"title": "Bad entry", "description": "no url"},
]


def test_firecrawl_candidates_basic():
    cands = _candidates_from_firecrawl_results(FIRECRAWL_RESULTS)
    assert len(cands) == 2  # bad entry skipped
    urls = [c.source_url for c in cands]
    assert "https://boards.greenhouse.io/esri/jobs/1001" in urls
    assert "https://www.linkedin.com/jobs/view/2002" in urls


def test_firecrawl_raw_title_and_snippet():
    [c1, c2] = _candidates_from_firecrawl_results(FIRECRAWL_RESULTS)
    assert c1.raw_title == "GIS Analyst at Esri"
    assert c1.raw_snippet == "Redlands, CA — GIS role at Esri"


# --- discover: happy-path end-to-end with mocked HTTP ------------------------

_MOCK_FC_RESPONSE = MagicMock()
_MOCK_FC_RESPONSE.data = [
    MagicMock(
        url="https://jobs.lever.co/acme/1",
        metadata={"title": "GIS Analyst", "description": "Acme Corp"},
    ),
    MagicMock(
        url="https://jobs.lever.co/acme/1?utm_source=indeed",  # dup
        metadata={"title": "GIS Analyst", "description": "Acme Corp"},
    ),
    MagicMock(
        url="https://www.usajobs.gov/job/42",
        metadata={"title": "Cartographer", "description": "USGS"},
    ),
]


def _mock_httpx_usajobs(*_, **__):
    r = MagicMock()
    r.raise_for_status = lambda: None
    r.json.return_value = USAJOBS_RESPONSE
    return r


@patch("gisjobs.discover.config.FIRECRAWL_API_KEY", "fc-test")
@patch("gisjobs.discover.config.USAJOBS_API_KEY", "test")
@patch("gisjobs.discover.config.USAJOBS_EMAIL", "test@test.com")
@patch("gisjobs.discover.FirecrawlApp")
@patch("gisjobs.discover.httpx.get", side_effect=_mock_httpx_usajobs)
def test_discover_dedupes_and_respects_limit(mock_http, mock_fc_cls):
    mock_fc = MagicMock()
    mock_fc.search.return_value = _MOCK_FC_RESPONSE
    mock_fc_cls.return_value = mock_fc

    cands = discover(limit=10)
    # 2 unique from firecrawl (1 deduped) + 2 from usajobs = 4, all ≤ limit
    assert len(cands) <= 10
    assert len(cands) > 0
    urls = [c.source_url for c in cands]
    # no duplicates
    assert len(urls) == len(set(urls))


@patch("gisjobs.discover.config.FIRECRAWL_API_KEY", "")
@patch("gisjobs.discover.config.USAJOBS_API_KEY", "")
@patch("gisjobs.discover.config.USAJOBS_EMAIL", "")
def test_discover_graceful_without_keys():
    """With no keys configured, discover should return empty rather than crash."""
    cands = discover(limit=5)
    assert cands == []
