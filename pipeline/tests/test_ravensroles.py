"""Tests for ravensroles.py — mocked HTTP, no live API calls."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import httpx

from gisjobs.models import SourceType
from gisjobs.ravensroles import VENDOR, _candidate, discover_ravens_roles

SAMPLE_ROWS = [
    {
        "Job Title": "GIS Analyst",
        "Job Link": "https://www.governmentjobs.com/jobs/111/gis-analyst",
        "Employer": "City of Boston",
        "Location": "Boston, MA",
        "Pay": "Full-Time | $70,000.00 - $85,000.00 Annually",
        "Posted Date": "08/07/2026",
        "Closing Date": "Not Specified",
        "Section": "GIS",
        "Scraper": "GovJobs",
        "Latitude": 42.3554334,
        "Longitude": -71.0605,
        "MaxAnnualSalary": 85000,
        "Job Type": "Full-Time",
    },
    {
        "Job Title": "Environmental Analyst 2",
        "Job Link": "https://www.governmentjobs.com/jobs/222/env-analyst",
        "Employer": "State of Connecticut",
        "Location": "Hartford, CT",
        "Pay": "Full Time | $80,000.00 Annually",
        "Posted Date": "08/01/2026",
        "Closing Date": "Not Specified",
        "Section": "Environmental Science",
        "Scraper": "GovJobs",
        "Latitude": 41.764582,
        "Longitude": -72.682187,
        "MaxAnnualSalary": 80000,
        "Job Type": "Full-Time",
    },
    {
        "Job Title": "GIS Technician",
        "Job Link": "https://www.governmentjobs.com/jobs/333/gis-tech",
        "Employer": "City of Austin",
        "Location": "Austin, TX",
        "Pay": "Full-Time | $55,000 Annually",
        "Posted Date": "08/05/2026",
        "Closing Date": "Not Specified",
        "Section": "GIS",
        "Scraper": "GovJobs",
        "Latitude": 30.2672,
        "Longitude": -97.7431,
        "MaxAnnualSalary": 55000,
        "Job Type": "Full-Time",
    },
    {
        "Job Title": "Remote GIS Specialist",
        "Job Link": "https://boards.greenhouse.io/acme/jobs/444",
        "Employer": "Acme Geo",
        "Location": "Remote",
        "Pay": "Full-Time | $90,000 Annually",
        "Posted Date": "08/06/2026",
        "Closing Date": "Not Specified",
        "Section": "GIS",
        "Scraper": "RSS",
        "Latitude": None,
        "Longitude": None,
        "MaxAnnualSalary": 90000,
        "Job Type": "Full-Time",
    },
    {
        "Job Title": "Receptionist",
        "Job Link": "https://www.governmentjobs.com/jobs/555/receptionist",
        "Employer": "Town of Salem",
        "Location": "Salem, MA",
        "Pay": "Full-Time | $40,000 Annually",
        "Posted Date": "08/07/2026",
        "Closing Date": "Not Specified",
        "Section": "Education/Outreach",
        "Scraper": "Massachusetts",
        "Latitude": 42.5195,
        "Longitude": -70.8967,
        "MaxAnnualSalary": 40000,
        "Job Type": "Full-Time",
    },
]


def test_candidate_keeps_ne_gis_with_coords():
    cand = _candidate(SAMPLE_ROWS[0])
    assert cand is not None
    assert cand.ats_vendor == VENDOR
    assert cand.source_type == SourceType.BOARD
    assert "governmentjobs.com" in cand.source_url
    assert cand.payload["lat"] == 42.3554334
    assert cand.payload["salary_max"] == 85000


def test_candidate_drops_out_of_scope_onsite():
    assert _candidate(SAMPLE_ROWS[2]) is None  # Austin TX GIS


def test_candidate_keeps_remote():
    cand = _candidate(SAMPLE_ROWS[3])
    assert cand is not None
    assert cand.payload["remote"] is True


def test_candidate_drops_irrelevant_title():
    assert _candidate(SAMPLE_ROWS[4]) is None  # Receptionist


def test_candidate_remote_sensing_is_not_remote_work():
    row = {
        "Job Title": "Research Scientist - Remote Sensing",
        "Job Link": "https://www.jobs.virginia.gov/jobs/remote-sensing-blacksburg",
        "Employer": "Virginia Tech",
        "Location": "Blacksburg, VA",
        "Pay": "Not Specified",
        "Posted Date": "08/07/2026",
        "Section": "GIS",
        "Latitude": 37.23,
        "Longitude": -80.41,
        "MaxAnnualSalary": None,
        "Job Type": "Full-Time",
    }
    assert _candidate(row) is None


def test_discover_ravens_roles_gates_and_dedupes():
    mock_resp = MagicMock()
    mock_resp.raise_for_status = MagicMock()
    mock_resp.json.return_value = SAMPLE_ROWS + [SAMPLE_ROWS[0]]  # dup URL

    mock_client = MagicMock()
    mock_client.__enter__.return_value = mock_client
    mock_client.__exit__.return_value = False
    mock_client.get.return_value = mock_resp

    with patch("gisjobs.ravensroles.httpx.Client", return_value=mock_client):
        cands = discover_ravens_roles(50)

    titles = {c.raw_title for c in cands}
    assert "GIS Analyst" in titles
    assert "Environmental Analyst 2" in titles
    assert "Remote GIS Specialist" in titles
    assert "GIS Technician" not in titles
    assert "Receptionist" not in titles
    assert len(cands) == 3


def test_discover_ravens_roles_empty_on_http_error():
    mock_client = MagicMock()
    mock_client.__enter__.return_value = mock_client
    mock_client.__exit__.return_value = False
    mock_client.get.side_effect = httpx.ConnectError("down")

    with patch("gisjobs.ravensroles.httpx.Client", return_value=mock_client):
        assert discover_ravens_roles(10) == []


def test_discover_ravens_roles_respects_limit_zero():
    assert discover_ravens_roles(0) == []
