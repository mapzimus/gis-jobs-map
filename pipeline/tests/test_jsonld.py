"""Tests for jsonld.py — pure parsing of schema.org JobPosting pages."""

from __future__ import annotations

import json

from gisjobs import jsonld

NEOGOV_PAGE = """<html><head><title>GIS Analyst | Job Details tab | Career Pages</title>
<script type="application/ld+json">
{"@context":"http://schema.org","@type":"JobPosting","title":"GIS &amp; Information Systems Administrator",
 "description":"<p>Under general direction, <strong>maintains</strong> the agency GIS.</p>",
 "datePosted":"2026-09-02T00:00:00","validThrough":"2026-10-01",
 "hiringOrganization":{"@type":"Organization","name":"Regional Government Services"},
 "jobLocation":[{"@type":"Place","address":{"@type":"PostalAddress","addressLocality":"Ukiah","addressRegion":"CA","addressCountry":"US"}}],
 "employmentType":["FULL_TIME"],
 "baseSalary":{"@type":"MonetaryAmount","currency":"USD","value":{"@type":"QuantitativeValue","minValue":85000,"maxValue":110000,"unitText":"YEAR"}}}
</script></head><body></body></html>"""

REMOTE_PAGE = """<script type="application/ld+json">
[{"@type":"WebPage"},{"@type":"JobPosting","title":"Remote Cartographer","description":"Maps.",
 "hiringOrganization":{"name":"Atlas Co"},"jobLocationType":"TELECOMMUTE",
 "applicantLocationRequirements":{"@type":"Country","name":"USA"},
 "baseSalary":{"currency":"USD","value":{"value":28,"unitText":"HOUR"}}}]
</script>"""

GRAPH_PAGE = """<script type='application/ld+json'>
{"@context":"https://schema.org","@graph":[{"@type":"Organization","name":"X"},
 {"@type":"JobPosting","title":"Survey Technician","description":"Field work",
  "jobLocation":{"@type":"Place","address":"Westford, MA 01886"}}]}
</script>"""


def test_parse_neogov_style_posting():
    p = jsonld.parse_jobposting(NEOGOV_PAGE)
    assert p is not None
    assert p["title"] == "GIS & Information Systems Administrator"
    assert p["employer"] == "Regional Government Services"
    assert p["description"] == "Under general direction, maintains the agency GIS."
    assert p["location"] == "Ukiah, CA"
    assert p["remote"] is False
    assert p["posted"].startswith("2026-09-02")
    assert p["employment_type"] == "FULL_TIME"
    assert (p["salary_min"], p["salary_max"]) == (85000, 110000)


def test_parse_remote_posting_and_hourly_salary_ignored():
    p = jsonld.parse_jobposting(REMOTE_PAGE)
    assert p is not None
    assert p["remote"] is True
    assert p["location"] == "Remote - USA"
    assert p["employer"] == "Atlas Co"
    # $28/hr must not become a "salary under the floor" signal.
    assert (p["salary_min"], p["salary_max"]) == (None, None)


def test_parse_graph_and_string_address():
    p = jsonld.parse_jobposting(GRAPH_PAGE)
    assert p is not None
    assert p["title"] == "Survey Technician"
    assert p["location"] == "Westford, MA 01886"


def test_parse_returns_none_without_jobposting():
    assert jsonld.parse_jobposting("<html><body>no data</body></html>") is None
    assert jsonld.parse_jobposting(
        '<script type="application/ld+json">{"@type":"Organization"}</script>'
    ) is None
    assert jsonld.parse_jobposting('<script type="application/ld+json">{not json</script>') is None


def test_page_fallback_uses_title_and_body():
    page = """<html><head><title>GIS Analyst II - LandTech Consultants Inc.</title></head>
    <body><nav>Home Services</nav><h1 class="x"> </h1>
    <div>GIS Analyst II Westford, MA. Maintain the enterprise geodatabase.</div>
    <footer>© LandTech</footer></body></html>"""
    p = jsonld.parse_page_fallback(page)
    assert p is not None
    assert p["title"] == "GIS Analyst II"
    assert p["description"].startswith("GIS Analyst II Westford, MA. Maintain")
    assert "Home Services" not in p["description"]


def test_page_fallback_keeps_pipe_suffix_out():
    page = "<title>JUNIOR CIVIL ENGINEER, GRADE 3 - WATER OPERATIONS | City of Worcester</title><body>x</body>"
    p = jsonld.parse_page_fallback(page)
    assert p["title"] == "JUNIOR CIVIL ENGINEER, GRADE 3 - WATER OPERATIONS"


def test_page_fallback_prefers_title_tag_over_labelled_h1_and_keeps_header_text():
    page = """<html><head><title>Director of Geomatics - LandTech Consultants Inc.</title></head>
    <body><header><nav>Menu</nav></header><h1>Job Position Director of Geomatics</h1>
    <div>Location: Westford, MA. Job Description: The Director of Geomatics leads survey.</div>
    <footer>© LandTech</footer></body></html>"""
    p = jsonld.parse_page_fallback(page)
    assert p["title"] == "Director of Geomatics"
    assert "Location: Westford, MA" in p["description"]
    assert "Menu" not in p["description"]


def test_fetch_jobposting_uses_fallback_only_when_asked(monkeypatch):
    monkeypatch.setattr(jsonld, "fetch_html", lambda url, **kw: "<title>Planner - Town</title><body>Plan things</body>")
    assert jsonld.fetch_jobposting("https://example.org/j") is None
    p = jsonld.fetch_jobposting("https://example.org/j", fallback=True)
    assert p["title"] == "Planner"
    assert p["url"] == "https://example.org/j"


def test_fetch_jobposting_none_on_http_failure(monkeypatch):
    monkeypatch.setattr(jsonld, "fetch_html", lambda url, **kw: None)
    assert jsonld.fetch_jobposting("https://example.org/j", fallback=True) is None


def test_fetch_html_retries_403_through_stdlib(monkeypatch):
    from unittest.mock import MagicMock
    denied = MagicMock(); denied.status_code = 403
    monkeypatch.setattr(jsonld.httpx, "get", lambda *a, **k: denied)
    monkeypatch.setattr(jsonld, "_fetch_html_stdlib", lambda url, timeout: "<title>ok</title>")
    assert jsonld.fetch_html("https://www.worcesterma.gov/x") == "<title>ok</title>"
