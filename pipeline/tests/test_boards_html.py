"""Tests for the HTML / Jibe / Jobvite / iCIMS board fetchers in atsboards.py."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

from gisjobs import atsboards, config

ICIMS_PAGE = """<ul><li>
<div class="col-xs-12 title"> <a href="https://careers-geosyntec.icims.com/jobs/4483/cad-technologist/job?in_iframe=1" class="iCIMS_Anchor" title="4483 - CAD Technologist">
 <span class="sr-only field-label">Title</span> <h3 > CAD Technologist</h3> </a> </div>
<div class="col-xs-12 description"> Geosyntec has an <b>opportunity</b> for a CAD Technologist...</div>
<div class="col-xs-12 additionalFields"> <dl class="iCIMS_JobHeaderGroup">
 <div class="iCIMS_JobHeaderTag"> <dt class="iCIMS_JobHeaderField">Job Locations</dt> <dd class="iCIMS_JobHeaderData"><span > US-MA-Acton</span> </dd> </div>
 <div class="iCIMS_JobHeaderTag"> <dt class="iCIMS_JobHeaderField">Position Type</dt> <dd class="iCIMS_JobHeaderData"><span > Regular Full-Time</span> </dd> </div>
 <div class="iCIMS_JobHeaderTag"> <dt class="iCIMS_JobHeaderField">Remote</dt> <dd class="iCIMS_JobHeaderData"><span > No</span> </dd> </div>
</dl></div></li><li>
<div class="col-xs-12 title"> <a href="https://careers-geosyntec.icims.com/jobs/4306/principal-solid-waste-engineer-or-geologist/job?in_iframe=1" class="iCIMS_Anchor" title="4306 - Principal">
 <h3 > Principal Solid Waste Engineer or Geologist</h3> </a> </div>
<div class="col-xs-12 description"> Midwest offices with remote or hybrid...</div>
<div class="col-xs-12 additionalFields"><dl><div class="iCIMS_JobHeaderTag"><dt class="iCIMS_JobHeaderField">Remote</dt><dd class="iCIMS_JobHeaderData"><span>Yes</span></dd></div></dl></div>
</li></ul><div class="iCIMS_Paginator_Bottom"> </div>"""

JOBVITE_PAGE = """<table class="jv-job-list"><tbody>
<tr><td class="jv-job-list-name"> <a href="/camsyscareers/job/oExIAfwd">Transportation Analyst</a> </td>
<td class="jv-job-list-location"> Open, United States </td></tr>
<tr><td class="jv-job-list-name"> <a href="/camsyscareers/job/oxECAfw7">Senior Planner</a> </td>
<td class="jv-job-list-location"> Los Angeles, CA </td></tr>
<tr><td class="jv-job-list-name"> <a href="/camsyscareers/job/oxECAfw7">Senior Planner</a> </td>
<td class="jv-job-list-location"> dup </td></tr>
</tbody></table>"""

WORCESTER_PAGE = """<table><tr><td class="views-field views-field-title"><a href="/human-resources/employment-opportunities/aide-city-council/48879" hreflang="en">AIDE TO THE CITY COUNCIL</a> </td></tr>
<tr><td><a href="/human-resources/employment-opportunities/gis-analyst/48901">GIS &amp; Data Analyst</a></td></tr>
<tr><td><a href="/human-resources/employment-opportunities/gis-analyst/48901">GIS &amp; Data Analyst</a></td></tr>
<tr><td><a href="/human-resources">Human Resources</a></td></tr></table>"""


def _resp(text="", payload=None):
    r = MagicMock()
    r.raise_for_status = lambda: None
    r.text = text
    r.json.return_value = payload
    return r


def test_icims_list_parses_titles_fields_and_stops_on_empty_page():
    pages = iter([_resp(ICIMS_PAGE), _resp("<ul></ul>")])
    client = MagicMock()
    client.__enter__.return_value = client
    client.get.side_effect = lambda *a, **k: next(pages)
    with patch("gisjobs.atsboards.httpx.Client", return_value=client):
        rows = atsboards.fetch_board("icims", "careers-geosyntec")
    assert [r["id"] for r in rows] == ["4483", "4306"]
    assert rows[0]["title"] == "CAD Technologist"
    assert rows[0]["location"] == "US-MA-Acton"
    assert rows[0]["employment_type"] == "Regular Full-Time"
    assert rows[0]["remote"] is False and rows[1]["remote"] is True
    assert rows[0]["url"] == "https://careers-geosyntec.icims.com/jobs/4483/cad-technologist/job"
    assert "opportunity for a CAD Technologist" in rows[0]["description"]
    assert client.get.call_count == 2
    assert atsboards.posting_title("icims", rows[0]) == "CAD Technologist"
    assert atsboards.posting_id("icims", rows[0]) == "4483"
    assert atsboards.posting_location("icims", rows[1]) == "Remote"


def test_jibe_pages_by_total_and_normalizes_records():
    payload = {"totalCount": 1, "jobs": [{"data": {
        "slug": "26711", "req_id": "26711", "title": "Lead Solution Architect – GIS - Utilities",
        "description": "<p>Utilities GIS</p>", "city": "Newark", "state": "New Jersey",
        "full_location": "Newark, New Jersey", "location_type": "LAT_LNG",
        "posted_date": "2026-09-03T12:24:00+0000", "employment_type": "FULL_TIME"}}]}
    client = MagicMock()
    client.__enter__.return_value = client
    client.get.return_value = _resp(payload=payload)
    with patch("gisjobs.atsboards.httpx.Client", return_value=client):
        rows = atsboards.fetch_board("jibe", "careers.trccompanies.com")
    # Same record comes back for every search term; it is kept once.
    assert len(rows) == 1
    assert rows[0]["url"] == "https://careers.trccompanies.com/jobs/26711"
    assert rows[0]["location"] == "Newark, New Jersey"
    assert rows[0]["posted"].startswith("2026-09-03")
    # totalCount 1 → one page per term, no further pagination.
    assert client.get.call_count == len(atsboards._JIBE_SEARCH_TERMS)


def test_jobvite_list_dedupes_and_builds_urls():
    with patch("gisjobs.atsboards.httpx.get", return_value=_resp(JOBVITE_PAGE)):
        rows = atsboards.fetch_board("jobvite", "camsyscareers")
    assert [(r["title"], r["location"]) for r in rows] == [
        ("Transportation Analyst", "Open, United States"), ("Senior Planner", "Los Angeles, CA"),
    ]
    assert rows[0]["url"] == "https://jobs.jobvite.com/camsyscareers/job/oExIAfwd"


def test_html_board_uses_registry_pattern(monkeypatch):
    monkeypatch.setitem(config.HTML_BOARDS, "worcester", {
        "list_url": "https://www.worcesterma.gov/human-resources/employment-opportunities",
        "link_pattern": r"/human-resources/employment-opportunities/[a-z0-9-]+/\d+",
        "location": "Worcester, MA",
    })
    with patch("gisjobs.jsonld.fetch_html", return_value=WORCESTER_PAGE):
        rows = atsboards.fetch_board("html", "worcester")
    assert [r["title"] for r in rows] == ["AIDE TO THE CITY COUNCIL", "GIS & Data Analyst"]
    assert rows[1]["url"] == "https://www.worcesterma.gov/human-resources/employment-opportunities/gis-analyst/48901"
    assert atsboards.posting_location("html", rows[1]) == "Worcester, MA"
    assert atsboards.board_employer("html", "worcester") == "City of Worcester"


LANDTECH_PAGE = """<div><a href="/careers/director-of-geomatics/" class="elementor-icon"><i></i></a>
<p>Director of Geomatics</p><h3><a href="/careers/director-of-geomatics/" > Westford, MA </a></h3>
<a href="https://www.landtechinc.com/careers/gis-analyst-2/" class="elementor-icon"><i></i></a>
<h3><a href="https://www.landtechinc.com/careers/gis-analyst-2/" > Westford, MA - Hybrid </a></h3></div>"""


def test_html_board_slug_titles_and_location_from_link_text(monkeypatch):
    monkeypatch.setitem(config.HTML_BOARDS, "landtech", {
        "list_url": "https://www.landtechinc.com/careers/",
        "link_pattern": r"(?:https://www\.landtechinc\.com)?/careers/[a-z0-9-]+/?",
        "title": "slug",
        "location": "Westford, MA",
    })
    with patch("gisjobs.jsonld.fetch_html", return_value=LANDTECH_PAGE):
        rows = atsboards.fetch_board("html", "landtech")
    assert [(r["title"], r["location"]) for r in rows] == [
        ("Director Of Geomatics", "Westford, MA"), ("Gis Analyst 2", "Westford, MA - Hybrid"),
    ]
    assert rows[1]["url"] == "https://www.landtechinc.com/careers/gis-analyst-2/"
    assert rows[1]["title_from_slug"] is True


def test_jobvite_open_location_counts_as_remote():
    page = ('<td class="jv-job-list-name"> <a href="/camsyscareers/job/oA1">Transportation Analyst</a> </td>'
            '<td class="jv-job-list-location"> Open, United States </td>')
    with patch("gisjobs.atsboards.httpx.get", return_value=_resp(page)):
        [row] = atsboards.fetch_board("jobvite", "camsyscareers")
    assert row["remote"] is True
    assert atsboards.posting_location("jobvite", row) == "Open, United States"


def test_html_board_unknown_key_is_empty():
    assert atsboards.fetch_board("html", "nope") == ()


def test_registry_entries_have_known_vendors_and_html_keys():
    known = {"greenhouse", "lever", "ashby", "bamboo", "workday", "icims", "jibe", "jobvite", "html"}
    for vendor, slug, _employer in config.ATS_BOARDS:
        assert vendor in known, vendor
        if vendor == "html":
            assert slug in config.HTML_BOARDS, slug
        if vendor == "workday":
            assert atsboards.parse_workday_slug(slug) is not None, slug
