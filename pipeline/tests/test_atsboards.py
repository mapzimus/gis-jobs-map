"""Tests for atsboards.py — vendor payload normalization and failure modes.

The three vendors disagree on everything: Lever returns a bare array while
Greenhouse and Ashby wrap in ``{"jobs": [...]}``; the title lives under
``text`` for Lever and ``title`` elsewhere; the URL is ``absolute_url`` /
``hostedUrl`` / ``jobUrl``. These tests pin those differences down.
"""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import httpx
import pytest

from gisjobs import atsboards

GH = {
    "id": 42,
    "title": "GIS Analyst",
    "absolute_url": "https://boards.greenhouse.io/esri/jobs/42",
    "content": "<p>Work with <b>ArcGIS</b></p>",
    "offices": [{"name": "Boston, MA"}],
}

LEVER = {
    "id": "abc-123",
    "text": "Geospatial Engineer",
    "hostedUrl": "https://jobs.lever.co/gridware/abc-123",
    "descriptionPlain": "Build mapping tools.",
    "categories": {"location": "Remote - US"},
}

ASHBY = {
    "id": "uuid-1",
    "title": "Remote Sensing Scientist",
    "jobUrl": "https://jobs.ashbyhq.com/iceye/uuid-1",
    "descriptionHtml": "<p>SAR imagery</p>",
    "locationName": "Helsinki, Finland",
}


# --- Envelope unwrapping ------------------------------------------------------

def _mock_response(payload):
    r = MagicMock()
    r.raise_for_status = lambda: None
    r.json.return_value = payload
    return r


@pytest.mark.parametrize("vendor,payload,expected", [
    ("greenhouse", {"jobs": [GH]}, 1),
    ("ashby", {"jobs": [ASHBY]}, 1),
    ("lever", [LEVER], 1),           # Lever returns a bare array
    ("greenhouse", {"jobs": []}, 0),
    ("lever", [], 0),
])
def test_fetch_board_unwraps_each_vendor_envelope(vendor, payload, expected):
    with patch("gisjobs.atsboards.httpx.get", return_value=_mock_response(payload)):
        assert len(atsboards.fetch_board(vendor, "slug")) == expected


def test_fetch_board_is_memoized_per_board():
    """Esri's board is 400+ postings — fetch it once, not once per candidate."""
    with patch("gisjobs.atsboards.httpx.get",
               return_value=_mock_response({"jobs": [GH]})) as mock_get:
        atsboards.fetch_board("greenhouse", "esri")
        atsboards.fetch_board("greenhouse", "esri")
        atsboards.fetch_board("greenhouse", "esri")
        assert mock_get.call_count == 1

        atsboards.fetch_board("greenhouse", "planetlabs")  # different board
        assert mock_get.call_count == 2


def test_fetch_board_returns_immutable_tuple():
    with patch("gisjobs.atsboards.httpx.get", return_value=_mock_response({"jobs": [GH]})):
        assert isinstance(atsboards.fetch_board("greenhouse", "esri"), tuple)


# --- Failure modes ------------------------------------------------------------

def test_dead_board_yields_nothing_instead_of_raising():
    """One bad slug must not abort a whole refresh."""
    with patch("gisjobs.atsboards.httpx.get", side_effect=httpx.HTTPError("404")):
        assert atsboards.fetch_board("greenhouse", "defunct") == ()


def test_non_json_body_yields_nothing():
    r = MagicMock()
    r.raise_for_status = lambda: None
    r.json.side_effect = ValueError("not json")
    with patch("gisjobs.atsboards.httpx.get", return_value=r):
        assert atsboards.fetch_board("greenhouse", "html-page") == ()


def test_unknown_vendor_yields_nothing():
    assert atsboards.fetch_board("workday", "acme") == ()


def test_malformed_records_are_skipped():
    payload = {"jobs": [GH, "not-a-dict", None]}
    with patch("gisjobs.atsboards.httpx.get", return_value=_mock_response(payload)):
        assert len(atsboards.fetch_board("greenhouse", "esri")) == 1


# --- Field accessors ----------------------------------------------------------

@pytest.mark.parametrize("vendor,raw,expected", [
    ("greenhouse", GH, "GIS Analyst"),
    ("lever", LEVER, "Geospatial Engineer"),   # 'text', not 'title'
    ("ashby", ASHBY, "Remote Sensing Scientist"),
])
def test_posting_title(vendor, raw, expected):
    assert atsboards.posting_title(vendor, raw) == expected


@pytest.mark.parametrize("vendor,raw,expected", [
    ("greenhouse", GH, "https://boards.greenhouse.io/esri/jobs/42"),
    ("lever", LEVER, "https://jobs.lever.co/gridware/abc-123"),
    ("ashby", ASHBY, "https://jobs.ashbyhq.com/iceye/uuid-1"),
])
def test_posting_url(vendor, raw, expected):
    assert atsboards.posting_url(vendor, "slug", raw) == expected


def test_greenhouse_url_falls_back_to_constructed_link():
    raw = {"id": 99}
    assert atsboards.posting_url("greenhouse", "esri", raw) == (
        "https://boards.greenhouse.io/esri/jobs/99"
    )


def test_posting_url_none_when_unavailable():
    assert atsboards.posting_url("greenhouse", "esri", {}) is None
    assert atsboards.posting_url("lever", "gridware", {}) is None


@pytest.mark.parametrize("vendor,raw,expected", [
    ("greenhouse", GH, "Boston, MA"),
    ("lever", LEVER, "Remote - US"),
    ("ashby", ASHBY, "Helsinki, Finland"),
])
def test_posting_location(vendor, raw, expected):
    assert atsboards.posting_location(vendor, raw) == expected


def test_posting_location_missing_is_empty_string():
    assert atsboards.posting_location("greenhouse", {}) == ""
    assert atsboards.posting_location("lever", {}) == ""
    assert atsboards.posting_location("ashby", {}) == ""


def test_ashby_location_reads_current_field_name():
    """Live Ashby boards return 'location'; 'locationName' is the old name.

    Reading only locationName left every Ashby posting location-less.
    """
    assert atsboards.posting_location(
        "ashby", {"location": "United Arab Emirates"}
    ) == "United Arab Emirates"
    assert atsboards.posting_location(
        "ashby", {"locationName": "Helsinki, Finland"}
    ) == "Helsinki, Finland"


def test_ashby_location_falls_back_to_postal_address():
    raw = {"address": {"postalAddress": {
        "addressLocality": "Abu Dhabi", "addressRegion": "Abu Dhabi",
        "addressCountry": "United Arab Emirates",
    }}}
    assert atsboards.posting_location("ashby", raw) == "Abu Dhabi, Abu Dhabi"


def test_posting_id_is_normalized_to_string():
    """Greenhouse ids are ints, Lever/Ashby are UUIDs — compare as strings."""
    assert atsboards.posting_id("greenhouse", GH) == "42"
    assert atsboards.posting_id("lever", LEVER) == "abc-123"
    assert atsboards.posting_id("ashby", ASHBY) == "uuid-1"
    assert atsboards.posting_id("greenhouse", {}) is None


def test_posting_description_per_vendor():
    assert "ArcGIS" in atsboards.posting_description("greenhouse", GH)
    assert "mapping" in atsboards.posting_description("lever", LEVER)
    assert "SAR" in atsboards.posting_description("ashby", ASHBY)


# --- Employer display names ---------------------------------------------------

def test_board_employer_uses_registry_name():
    """Slugs are machine ids; the UI should show the real company name."""
    assert atsboards.board_employer("greenhouse", "planetlabs") == "Planet Labs"
    assert atsboards.board_employer("greenhouse", "hawkeye360") == "HawkEye 360"
    assert atsboards.board_employer("ashby", "iceye") == "ICEYE"


def test_board_employer_falls_back_for_unregistered_slug():
    assert atsboards.board_employer("greenhouse", "acme-geo") == "Acme Geo"


def test_registry_slugs_are_unique():
    """A duplicated (vendor, slug) would double-fetch and double-count jobs."""
    from gisjobs import config
    keys = [(v, s) for v, s, _ in config.ATS_BOARDS]
    assert len(keys) == len(set(keys))


def test_registry_vendors_all_have_a_fetch_path():
    """Every registry vendor is either template-driven or custom-fetched.

    BambooHR and Workday don't fit the one-URL-template shape (Workday is a
    cookie-seeded POST, BambooHR has a separate detail endpoint), and the
    HTML-rendered vendors (iCIMS, Jobvite, plain pages) plus Jibe have
    dedicated fetchers inside atsboards instead of templates.
    """
    from gisjobs import config
    custom_fetch = {"bamboo", "workday", "icims", "jibe", "jobvite", "html"}
    for vendor, slug, _ in config.ATS_BOARDS:
        assert vendor in config.ATS_API_TEMPLATES or vendor in custom_fetch, (
            f"{vendor}/{slug} has neither an API template nor a custom fetcher"
        )


def test_workday_slug_encoding_roundtrips():
    from gisjobs.atsboards import parse_workday_slug
    assert parse_workday_slug("mitre:wd5:MITRE") == ("mitre", "wd5", "MITRE")
    assert parse_workday_slug("not-a-workday-slug") is None


def test_bamboo_accessors():
    """BambooHR list records: jobOpeningName + nested location{city,state}."""
    from gisjobs.atsboards import posting_id, posting_location, posting_title, posting_url
    raw = {
        "id": "127",
        "jobOpeningName": "Remote Sensing Technician",
        "location": {"city": "Worcester", "state": "Massachusetts"},
        "isRemote": None,
    }
    assert posting_title("bamboo", raw) == "Remote Sensing Technician"
    assert posting_location("bamboo", raw) == "Worcester, Massachusetts"
    assert posting_id("bamboo", raw) == "127"
    assert posting_url("bamboo", "bsccompanies", raw) == (
        "https://bsccompanies.bamboohr.com/careers/127"
    )
    assert posting_location("bamboo", {"isRemote": True}) == "Remote"


def test_workday_accessors():
    """Workday postings: title/locationsText/externalPath drive everything."""
    from gisjobs.atsboards import posting_id, posting_location, posting_title, posting_url
    raw = {
        "title": "GIS Data Analyst",
        "locationsText": "Bedford, MA",
        "externalPath": "/job/Bedford-MA/GIS-Data-Analyst_R12345",
    }
    assert posting_title("workday", raw) == "GIS Data Analyst"
    assert posting_location("workday", raw) == "Bedford, MA"
    assert posting_id("workday", raw) == "/job/Bedford-MA/GIS-Data-Analyst_R12345"
    assert posting_url("workday", "mitre:wd5:MITRE", raw) == (
        "https://mitre.wd5.myworkdayjobs.com/en-US/MITRE"
        "/job/Bedford-MA/GIS-Data-Analyst_R12345"
    )
