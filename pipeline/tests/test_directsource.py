"""Tests for directsource.py — tracing aggregator rows to employer pages."""

from __future__ import annotations

from unittest.mock import patch

import pytest

from gisjobs import config, directsource, gsearch
from gisjobs.models import Candidate, SourceType


def _jooble(title="GIS Analyst II", employer="LandTech Consultants, Inc.", location="Westford, MA"):
    return Candidate(
        source_url="https://jooble.org/away/123",
        source_type=SourceType.AGGREGATOR,
        ats_vendor="jooble",
        canonical_url="https://jooble.org/away/123",
        raw_title=title,
        raw_snippet=employer,
        payload={"title": title, "employer": employer, "location": location},
    )


@pytest.fixture(autouse=True)
def _keys(monkeypatch):
    monkeypatch.setattr(config, "GOOGLE_CSE_KEY", "k")
    monkeypatch.setattr(config, "GOOGLE_CSE_CX", "cx")
    monkeypatch.setattr(config, "GOOGLE_CSE_MAX_QUERIES", 50)
    monkeypatch.setattr(config, "GOOGLE_CSE_MAX_MATCHES", 2)
    gsearch.reset_budget()
    yield
    gsearch.reset_budget()


def test_needs_direct_source_only_for_aggregator_links():
    assert directsource.needs_direct_source(_jooble())
    traced = _jooble().model_copy(update={"canonical_url": "https://www.landtechinc.com/careers/gis-analyst-2/"})
    assert not directsource.needs_direct_source(traced)
    ats = Candidate(source_url="https://jobs.lever.co/x/1", source_type=SourceType.ATS, ats_vendor="lever")
    assert not directsource.needs_direct_source(ats)


def test_find_direct_url_skips_aggregators_and_checks_title():
    results = [
        {"url": "https://www.indeed.com/viewjob?jk=1", "title": "GIS Analyst II - LandTech"},
        {"url": "https://www.landtechinc.com/careers/director-of-geomatics/", "title": "Director of Geomatics"},
        {"url": "https://www.landtechinc.com/careers/gis-analyst-2/", "title": "GIS Analyst II - LandTech Consultants"},
    ]
    with patch("gisjobs.gsearch.search", return_value=results) as mock_search:
        assert directsource.find_direct_url(_jooble()) == "https://www.landtechinc.com/careers/gis-analyst-2/"
    assert mock_search.call_args[0][0] == '"GIS Analyst II" "LandTech Consultants, Inc."'


def test_find_direct_url_needs_title_and_employer():
    with patch("gisjobs.gsearch.search") as mock_search:
        assert directsource.find_direct_url(_jooble(employer="Unknown")) is None
    assert not mock_search.called


def test_match_candidates_prefers_new_england_and_respects_budget():
    far = _jooble(title="Cartographer", employer="Far Co", location="Denver, CO")
    ne1 = _jooble(title="GIS Analyst", employer="Town of Salem", location="Salem, MA")
    ne2 = _jooble(title="GIS Tech", employer="City of Nashua", location="Nashua, New Hampshire")
    calls = []

    def fake_search(query, num=10):
        calls.append(query)
        return [{"url": "https://www.example-town.gov/jobs/1", "title": query.split('"')[1]}]

    with patch("gisjobs.gsearch.search", side_effect=fake_search):
        out = directsource.match_candidates([far, ne1, ne2])

    # Budget of 2 goes to the two New England rows; Denver waits.
    assert len(calls) == 2
    assert out[1].canonical_url == "https://www.example-town.gov/jobs/1"
    assert out[2].canonical_url == "https://www.example-town.gov/jobs/1"
    assert out[0].canonical_url == "https://jooble.org/away/123"
    assert out[0] is far  # untouched objects pass through


def test_match_candidates_noop_without_keys(monkeypatch):
    monkeypatch.setattr(config, "GOOGLE_CSE_KEY", "")
    cands = [_jooble()]
    assert directsource.match_candidates(cands) == cands
