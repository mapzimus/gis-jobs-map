"""Tests for nicheboards.py — mocked HTTP, no real board fetches."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import httpx

from gisjobs.models import SourceType
from gisjobs.nicheboards import (
    _parse_conservation,
    _title_from_conservation_slug,
    discover_niche_boards,
)

SAMPLE_HTML = """
<html><body>
<a href="/job-listing-gis-analyst-boston-massachusetts/111">GIS Analyst</a>
<a href="https://www.conservationjobboard.com/job-listing-environmental-analyst-portland-maine/222">
  Environmental Analyst
</a>
<a href="/job-listing-community-organizer-boston-massachusetts/333">Organizer</a>
<a href="/job-listing-data-scientist-remote/444">Data Scientist</a>
<a href="/job-listing-forest-tech-abingdon-virginia/555">Forest Tech</a>
<a href="/job-listing-remote-sensing-specialist-costa-rica/666">Remote Sensing</a>
</body></html>
"""


def test_title_from_conservation_slug():
    assert "Gis Analyst Boston Massachusetts" in _title_from_conservation_slug(
        "job-listing-gis-analyst-boston-massachusetts"
    )


def test_parse_keeps_ne_and_remote_relevant_only():
    cands = _parse_conservation(
        SAMPLE_HTML, base_url="https://www.conservationjobboard.com/gis-jobs"
    )
    titles = {c.raw_title for c in cands}
    # GIS Analyst Boston + Environmental Analyst Maine + remote Data Scientist
    assert any("Gis Analyst" in t for t in titles)
    assert any("Environmental Analyst" in t for t in titles)
    assert any("Data Scientist" in t for t in titles)
    # Community organizer is not a lane title; Virginia forest tech is out of scope.
    assert not any("Organizer" in t for t in titles)
    assert not any("Virginia" in t or "Abingdon" in t for t in titles)
    # "remote-sensing" (discipline) must NOT count as remote-work location.
    assert not any("Costa Rica" in t for t in titles)
    assert all(c.source_type == SourceType.BOARD for c in cands)


def test_discover_niche_boards_empty_without_pages():
    with patch("gisjobs.nicheboards.config.NICHE_BOARD_PAGES", []):
        assert discover_niche_boards(10) == []


def test_discover_niche_boards_fetches_configured_pages():
    page = {
        "provider": "conservation",
        "url": "https://www.conservationjobboard.com/massachusetts",
    }
    mock_resp = MagicMock()
    mock_resp.raise_for_status = MagicMock()
    mock_resp.text = SAMPLE_HTML
    mock_resp.url = page["url"]

    with patch("gisjobs.nicheboards.config.NICHE_BOARD_PAGES", [page]):
        with patch("gisjobs.nicheboards.httpx.get", return_value=mock_resp):
            cands = discover_niche_boards(10)
    assert len(cands) >= 1
    assert all(c.source_type == SourceType.BOARD for c in cands)


def test_discover_niche_boards_tolerates_http_errors():
    page = {
        "provider": "conservation",
        "url": "https://www.conservationjobboard.com/massachusetts",
    }
    with patch("gisjobs.nicheboards.config.NICHE_BOARD_PAGES", [page]):
        with patch(
            "gisjobs.nicheboards.httpx.get",
            side_effect=httpx.HTTPError("boom"),
        ):
            assert discover_niche_boards(10) == []
