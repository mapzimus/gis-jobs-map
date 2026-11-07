"""Tests for discover.py — mocked HTTP, no real API calls."""

from __future__ import annotations

import json
from unittest.mock import MagicMock, patch

import pytest

from gisjobs.discover import (
    _candidates_from_board,
    _candidates_from_firecrawl_results,
    _candidates_from_usajobs,
    _interleave,
    _location_may_be_in_scope,
    discover,
)
from gisjobs.models import SourceType


@pytest.fixture(autouse=True)
def _no_real_board_calls():
    """Hard stop on real network I/O from ATS / niche discovery.

    ``discover`` now always enumerates the ATS registry and niche boards, so
    without this every test in this module would hit live HTTP. Tests that
    want board data patch ``fetch_board`` / niche themselves; inner patches
    take precedence.
    """
    with patch("gisjobs.atsboards.fetch_board", return_value=()):
        with patch("gisjobs.nicheboards.discover_niche_boards", return_value=[]):
            with patch("gisjobs.discover.config.FIRECRAWL_SEARCH_PAUSE_S", 0):
                yield


# Realistic Greenhouse board records (shape matches the public API).
GH_BOARD_JOB = {
    "id": 5185281007,
    "title": "GIS Analyst",
    "absolute_url": "https://boards.greenhouse.io/esri/jobs/5185281007",
    "content": "Maintain enterprise geospatial layers using ArcGIS Pro.",
    "offices": [{"name": "Boston, MA"}],
    "updated_at": "2026-07-30T12:00:00Z",
}

GH_LOGISTICS_JOB = {
    "id": 5185281008,
    "title": "Manager, Logistics",
    "absolute_url": "https://boards.greenhouse.io/esri/jobs/5185281008",
    "content": "Own inbound freight and warehouse throughput.",
    "offices": [{"name": "Boston, MA"}],
    "updated_at": "2026-07-30T12:00:00Z",
}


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


def test_usajobs_drops_irrelevant_series_noise():
    """Series sweeps pull federal admin — titles must still clear is_relevant."""
    noisy = {
        "SearchResult": {
            "SearchResultItems": [
                {
                    "MatchedObjectDescriptor": {
                        "PositionTitle": "Work and Family Life Coordinator",
                        "OrganizationName": "Navy",
                        "PositionURI": "https://www.usajobs.gov/job/1",
                    }
                },
                {
                    "MatchedObjectDescriptor": {
                        "PositionTitle": "Green & Gold Congressional Aide",
                        "OrganizationName": "House",
                        "PositionURI": "https://www.usajobs.gov/job/2",
                    }
                },
                {
                    "MatchedObjectDescriptor": {
                        "PositionTitle": "GIS Analyst",
                        "OrganizationName": "USGS",
                        "PositionURI": "https://www.usajobs.gov/job/3",
                    }
                },
            ]
        }
    }
    cands = _candidates_from_usajobs(noisy)
    assert len(cands) == 1
    assert cands[0].raw_title == "GIS Analyst"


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
    by_url = {c.source_url: c for c in cands}
    assert by_url["https://www.linkedin.com/jobs/view/2002"].source_type.value == "aggregator"


def test_firecrawl_marks_gis_board_hosts():
    cands = _candidates_from_firecrawl_results([
        {
            "url": "https://www.gisjobs.com/search?listing=job&id=1",
            "title": "GIS Tech",
            "description": "Boston",
        },
        {
            "url": "https://www.governmentjobs.com/careers/boston/jobs/1",
            "title": "GIS Analyst",
            "description": "City of Boston",
        },
    ])
    assert all(c.source_type.value == "board" for c in cands)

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


@patch("gisjobs.seeds.discover_seeds", return_value=[])
@patch("gisjobs.neogov.discover_neogov", return_value=[])
@patch("gisjobs.remoteboards.discover_remote_boards", return_value=[])
@patch("gisjobs.discover.config.FIRECRAWL_API_KEY", "fc-test")
@patch("gisjobs.discover.config.USAJOBS_API_KEY", "test")
@patch("gisjobs.discover.config.USAJOBS_EMAIL", "test@test.com")
@patch("gisjobs.discover.FirecrawlApp")
@patch("gisjobs.discover.httpx.get", side_effect=_mock_httpx_usajobs)
def test_discover_dedupes_and_respects_limit(mock_http, mock_fc_cls, _mock_rb, _mock_ng, _mock_seeds):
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
@patch("gisjobs.seeds.discover_seeds", return_value=[])
@patch("gisjobs.neogov.discover_neogov", return_value=[])
@patch("gisjobs.remoteboards.discover_remote_boards", return_value=[])
@patch("gisjobs.discover.config.USAJOBS_EMAIL", "")
@patch("gisjobs.atsboards.fetch_board")
def test_discover_without_keys_still_finds_ats_jobs(mock_board, _mock_rb, _mock_ng, _mock_seeds):
    """No keys is not the same as no jobs.

    ATS boards are unauthenticated, so a bare checkout (and CI with no
    secrets) must still discover real postings. (Remote boards — the other
    key-free surface — are patched out so this test never touches the
    network.)
    """
    mock_board.side_effect = lambda vendor, slug: (
        (GH_BOARD_JOB,) if vendor == "greenhouse" else ()
    )
    cands = discover(limit=5)

    assert cands, "ATS discovery must work with no API keys configured"
    assert all(c.source_type == SourceType.ATS for c in cands)
    assert all(c.canonical_url for c in cands), "ATS hits are canonical by construction"


@patch("gisjobs.seeds.discover_seeds", return_value=[])
@patch("gisjobs.neogov.discover_neogov", return_value=[])
@patch("gisjobs.remoteboards.discover_remote_boards", return_value=[])
@patch("gisjobs.discover.config.FIRECRAWL_API_KEY", "")
@patch("gisjobs.discover.config.USAJOBS_API_KEY", "")
@patch("gisjobs.atsboards.fetch_board", return_value=())
def test_discover_graceful_when_every_source_is_empty(mock_board, _mock_rb, _mock_ng, _mock_seeds):
    """Dead boards and absent keys degrade to an empty list, not a crash."""
    assert discover(limit=5) == []


# --- ATS board discovery ------------------------------------------------------

def test_candidates_from_board_keeps_only_geospatial_roles():
    board = (GH_BOARD_JOB, GH_LOGISTICS_JOB)
    with patch("gisjobs.atsboards.fetch_board", return_value=board):
        cands = _candidates_from_board("greenhouse", "esri", "Esri")

    titles = [c.raw_title for c in cands]
    assert "GIS Analyst" in titles
    assert "Manager, Logistics" not in titles, "'gis' inside 'logistics' is not a GIS role"


def test_candidates_from_board_stamps_vendor_and_employer():
    with patch("gisjobs.atsboards.fetch_board", return_value=(GH_BOARD_JOB,)):
        [cand] = _candidates_from_board("greenhouse", "esri", "Esri")

    assert cand.ats_vendor == "greenhouse"
    assert cand.source_type == SourceType.ATS
    assert cand.raw_snippet == "Esri"
    assert cand.canonical_url == cand.source_url == GH_BOARD_JOB["absolute_url"]


def test_board_scope_filter_drops_confident_out_of_state():
    """A California office is out of scope; remote and New England are in."""
    ca = {**GH_BOARD_JOB, "offices": [{"name": "Redlands, CA"}]}
    with patch("gisjobs.atsboards.fetch_board", return_value=(ca,)):
        assert _candidates_from_board("greenhouse", "esri", "Esri", scope=True) == []
        assert _candidates_from_board("greenhouse", "esri", "Esri", scope=False)


@pytest.mark.parametrize("location,kept", [
    ("Boston, MA", True),
    ("Remote", True),
    ("Remote - US", True),
    ("Burlington, VT", True),
    ("", True),                      # unknown — decided later, not dropped here
    ("Somewhere Unparseable", True),  # unknown — ditto
    ("Redlands, CA", False),
    ("Austin, TX", False),
])
def test_location_scope_hint_is_lenient(location, kept):
    assert _location_may_be_in_scope(location) is kept


def test_interleave_spreads_budget_across_boards():
    """A huge board must not crowd out the smaller ones within the limit."""
    big = [f"big{i}" for i in range(5)]
    small = ["small0"]
    assert _interleave([big, small]) == [
        "big0", "small0", "big1", "big2", "big3", "big4",
    ]


def test_interleave_handles_empty_input():
    assert _interleave([]) == []
    assert _interleave([[], []]) == []
