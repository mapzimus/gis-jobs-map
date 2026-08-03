"""Tests for extract.py — mocked HTTP, no real API calls."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

from gisjobs.extract import (
    _extract_ashby,
    _extract_greenhouse,
    _extract_lever,
    _extract_usajobs_detail,
    extract,
)
from gisjobs.models import Candidate, SourceType


def _cand(**kw) -> Candidate:
    base = dict(
        source_url="https://boards.greenhouse.io/esri/jobs/1",
        source_type=SourceType.ATS,
        ats_vendor="greenhouse",
        canonical_url="https://boards.greenhouse.io/esri/jobs/1",
        raw_title="GIS Analyst",
    )
    base.update(kw)
    return Candidate(**base)


# --- Greenhouse --------------------------------------------------------------

GH_JOB = {
    "id": 1001,
    "title": "GIS Analyst",
    "content": "<p>Use ArcGIS Pro and PostGIS. Salary $80,000–$100,000. " * 30 + "</p>",
    "updated_at": "2026-06-01T00:00:00Z",
    "offices": [{"name": "Redlands, CA"}],
    "departments": [{"name": "GIS"}],
    "absolute_url": "https://boards.greenhouse.io/esri/jobs/1001",
    "metadata": [],
}


def test_greenhouse_extracts_core_fields():
    job = _extract_greenhouse("esri", 1001, GH_JOB)
    assert job is not None
    assert job.title == "GIS Analyst"
    assert job.canonical_url == "https://boards.greenhouse.io/esri/jobs/1001"
    assert job.ats_vendor == "greenhouse"
    assert "ArcGIS" in job.description


def test_greenhouse_null_content():
    bad = dict(GH_JOB)
    bad["content"] = None
    job = _extract_greenhouse("esri", 1001, bad)
    assert job is not None
    assert job.description == ""


# --- Lever -------------------------------------------------------------------

LEVER_JOB = {
    "id": "abc-123",
    "text": "Senior Remote Sensing Scientist",
    "descriptionPlain": "We at Planet are seeking an RS scientist. " * 30,
    "hostedUrl": "https://jobs.lever.co/planet/abc-123",
    "createdAt": 1748736000000,  # epoch ms
    "categories": {
        "location": "San Francisco, CA",
        "team": "Data Science",
        "commitment": "Full-time",
    },
    "salaryRange": {"min": 120000, "max": 155000, "currency": "USD"},
}


def test_lever_extracts_salary():
    job = _extract_lever("planet", LEVER_JOB)
    assert job is not None
    assert job.salary_min == 120000
    assert job.salary_max == 155000
    assert job.city is not None


def test_lever_missing_salary_is_null():
    no_sal = dict(LEVER_JOB)
    no_sal.pop("salaryRange", None)
    job = _extract_lever("planet", no_sal)
    assert job is not None
    assert job.salary_min is None
    assert job.salary_max is None


# --- Ashby -------------------------------------------------------------------

ASHBY_JOB = {
    "id": "xyz",
    "title": "Geospatial Data Engineer",
    "descriptionHtml": "<p>Build our parcel pipeline. " * 20 + "</p>",
    "jobUrl": "https://jobs.ashbyhq.com/regrid/xyz",
    "publishedAt": "2026-06-05T00:00:00Z",
    "isRemote": True,
    "locationName": None,
    "compensationTierSummary": None,
}


def test_ashby_remote_flag():
    job = _extract_ashby("regrid", ASHBY_JOB)
    assert job is not None
    assert job.remote is True
    assert job.state is None


# --- USAJOBS detail ----------------------------------------------------------

USAJOBS_DETAIL = {
    "SearchResult": {
        "SearchResultItems": [
            {
                "MatchedObjectDescriptor": {
                    "PositionTitle": "Cartographer",
                    "OrganizationName": "USGS",
                    "PositionURI": "https://www.usajobs.gov/job/789",
                    "PositionRemuneration": [{"MinimumRange": "72000", "MaximumRange": "94000"}],
                    "PositionLocation": [{"LocationName": "Denver, Colorado"}],
                    "PublicationStartDate": "2026-06-01",
                    "UserArea": {
                        "Details": {
                            "JobSummary": "Produce USGS topo quadrangles. " * 15,
                        }
                    },
                }
            }
        ]
    }
}


def _mock_get_usajobs(*_, **__):
    r = MagicMock()
    r.raise_for_status = lambda: None
    r.json.return_value = USAJOBS_DETAIL
    return r


def test_usajobs_detail_extracts_salary_and_location():
    """USAJOBS jobs build from the descriptor captured at DISCOVERY.

    No HTTP here on purpose: a re-query by URL-tail id silently matched
    nothing and returned the API's default first result, turning every
    federal job into the same unrelated posting. The payload path is the fix.
    """
    descriptor = (
        USAJOBS_DETAIL["SearchResult"]["SearchResultItems"][0]["MatchedObjectDescriptor"]
    )
    cand = _cand(
        source_url="https://www.usajobs.gov/job/789",
        source_type=SourceType.GOV,
        ats_vendor=None,
        canonical_url="https://www.usajobs.gov/job/789",
        payload=descriptor,
    )
    job = _extract_usajobs_detail(cand)
    assert job is not None
    assert job.salary_min == 72000
    assert job.salary_max == 94000
    assert "Denver" in (job.city or "")
    assert job.country == "US"
    assert job.source_type == SourceType.GOV


def test_usajobs_without_captured_descriptor_is_skipped():
    """A GOV candidate with no payload must be dropped, never re-queried."""
    cand = _cand(
        source_url="https://www.energy.gov/some-gis-job",
        source_type=SourceType.GOV,
        ats_vendor=None,
        canonical_url="https://www.energy.gov/some-gis-job",
    )
    assert _extract_usajobs_detail(cand) is None


# --- extract() dispatcher ----------------------------------------------------

@patch("gisjobs.extract.config.FIRECRAWL_API_KEY", "fc-test")
@patch("gisjobs.atsboards.httpx.get")
def test_extract_dispatches_greenhouse(mock_http):
    """ATS-recognised vendor should hit the Greenhouse public API.

    Board fetching lives in atsboards (shared + memoized with discovery), so
    that is the seam the HTTP call goes through.
    """
    gh_board = {"jobs": [GH_JOB]}
    r = MagicMock()
    r.raise_for_status = lambda: None
    r.json.return_value = gh_board
    mock_http.return_value = r

    cand = _cand(
        source_url="https://boards.greenhouse.io/esri/jobs/1001",
        canonical_url="https://boards.greenhouse.io/esri/jobs/1001",
    )
    job = extract(cand)
    assert job is not None
    assert job.ats_vendor == "greenhouse"
    called_url = mock_http.call_args[0][0]
    assert "greenhouse.io" in called_url


@patch("gisjobs.extract.config.FIRECRAWL_API_KEY", "fc-test")
@patch("gisjobs.extract.httpx.get")
def test_extract_returns_none_on_http_error(mock_http):
    import httpx

    mock_http.side_effect = httpx.HTTPError("timeout")
    cand = _cand()
    assert extract(cand) is None


def test_extract_returns_none_for_unresolvable_aggregator():
    """Aggregator with no canonical url should not attempt extraction."""
    cand = _cand(
        source_url="https://www.indeed.com/viewjob?jk=1",
        source_type=SourceType.AGGREGATOR,
        ats_vendor=None,
        canonical_url=None,
    )
    result = extract(cand)
    assert result is None


# --- _strip_html --------------------------------------------------------------

def test_strip_html_handles_escaped_markup():
    """Greenhouse sends HTML-ESCAPED content.

    Stripping tags before unescaping is a no-op on "&lt;h2&gt;", and the
    unescape then produces a literal "<h2>" — which rendered as visible markup
    in the job detail pane.
    """
    from gisjobs.extract import _strip_html

    escaped = "&lt;h2&gt;&lt;strong&gt;About the role&lt;/strong&gt;&lt;/h2&gt;\n&lt;p&gt;Muon Space&lt;/p&gt;"
    out = _strip_html(escaped)
    assert out == "About the role Muon Space"
    assert "<" not in out and ">" not in out


def test_strip_html_handles_unescaped_markup():
    """Ashby sends real HTML — the same function must flatten it too."""
    from gisjobs.extract import _strip_html

    assert _strip_html("<p>SAR <b>imagery</b></p>") == "SAR imagery"


def test_strip_html_resolves_nested_entities():
    from gisjobs.extract import _strip_html

    assert _strip_html("&lt;p&gt;A&amp;nbsp;B&lt;/p&gt;") == "A B"
    assert _strip_html("<p>Research &amp; Development</p>") == "Research & Development"


def test_strip_html_empty_input():
    from gisjobs.extract import _strip_html

    assert _strip_html("") == ""
    assert _strip_html(None) == ""
