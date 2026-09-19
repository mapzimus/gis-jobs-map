"""Tests for gsearch.py — budget accounting and result shaping (no network)."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import httpx
import pytest

from gisjobs import config, gsearch


@pytest.fixture(autouse=True)
def _keys(monkeypatch):
    monkeypatch.setattr(config, "GOOGLE_CSE_KEY", "k")
    monkeypatch.setattr(config, "GOOGLE_CSE_CX", "cx")
    monkeypatch.setattr(config, "GOOGLE_CSE_MAX_QUERIES", 3)
    gsearch.reset_budget()
    yield
    gsearch.reset_budget()


def _resp(status=200, items=None):
    r = MagicMock()
    r.status_code = status
    r.raise_for_status = lambda: None
    r.json.return_value = {"items": items or []}
    return r


def test_disabled_without_both_halves(monkeypatch):
    monkeypatch.setattr(config, "GOOGLE_CSE_CX", "")
    assert not gsearch.enabled()
    assert gsearch.remaining() == 0
    assert gsearch.search("x") == []


def test_results_are_shaped_and_budget_counts_down():
    items = [{"link": "https://www.governmentjobs.com/careers/mapc/jobs/1/gis", "title": "GIS Analyst", "snippet": "MAPC"},
             {"title": "no link"}]
    with patch("gisjobs.gsearch.httpx.get", return_value=_resp(items=items)) as mock_get:
        out = gsearch.search("site:governmentjobs.com GIS")
    assert out == [{"url": "https://www.governmentjobs.com/careers/mapc/jobs/1/gis", "title": "GIS Analyst", "description": "MAPC"}]
    assert gsearch.remaining() == 2
    params = mock_get.call_args.kwargs["params"]
    assert params["q"] == "site:governmentjobs.com GIS" and params["cx"] == "cx"


def test_budget_stops_further_calls():
    with patch("gisjobs.gsearch.httpx.get", return_value=_resp()) as mock_get:
        for _ in range(5):
            gsearch.search("q")
    assert mock_get.call_count == 3


def test_quota_response_exhausts_budget():
    with patch("gisjobs.gsearch.httpx.get", return_value=_resp(status=429)) as mock_get:
        assert gsearch.search("q") == []
        assert gsearch.remaining() == 0
        gsearch.search("q")
    assert mock_get.call_count == 1


def test_http_error_returns_empty():
    with patch("gisjobs.gsearch.httpx.get", side_effect=httpx.ConnectError("down")):
        assert gsearch.search("q") == []
