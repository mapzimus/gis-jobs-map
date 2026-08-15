"""Tests for the Adzuna source — the surface that reaches New England.

Adzuna exists here because board enumeration cannot see New England's real GIS
employers (towns, state agencies, water authorities, consultancies). These
tests pin the parts that make it useful: correct state extraction, tracing an
aggregator link home, and never losing a job when that trace fails.
"""

from __future__ import annotations

import json
from unittest.mock import MagicMock, patch

import httpx
import pytest

from gisjobs import adzuna
from gisjobs.extract import _extract_adzuna
from gisjobs.models import Candidate, SourceType

# Shaped like a real Adzuna US result.
WORCESTER = {
    "id": "5012345678",
    "title": "GIS SUPPORT TECHNICIAN",
    "company": {"display_name": "City of Worcester"},
    "location": {
        "display_name": "Worcester, Worcester County",
        "area": ["US", "Massachusetts", "Worcester County", "Worcester"],
    },
    "redirect_url": "https://www.adzuna.com/land/ad/5012345678",
    "salary_min": 62800.0,
    "salary_max": 76540.0,
    "created": "2026-07-09T12:00:00Z",
    "contract_type": "permanent",
    "description": "Maintain the City's enterprise GIS and produce mapping products.",
}


def _resp(payload):
    r = MagicMock()
    r.raise_for_status = lambda: None
    r.json.return_value = payload
    return r


# --- Credential gating --------------------------------------------------------

def test_disabled_without_credentials():
    with patch.object(adzuna.config, "ADZUNA_APP_ID", ""), \
         patch.object(adzuna.config, "ADZUNA_APP_KEY", ""):
        assert adzuna.enabled() is False
        assert adzuna.search("GIS", "Boston, MA", distance_km=100) == []


def test_enabled_needs_both_halves():
    with patch.object(adzuna.config, "ADZUNA_APP_ID", "id"), \
         patch.object(adzuna.config, "ADZUNA_APP_KEY", ""):
        assert adzuna.enabled() is False


def test_credential_gap_names_missing_half():
    """The live failure mode: APP_ID set in Actions, APP_KEY left blank."""
    with patch.object(adzuna.config, "ADZUNA_APP_ID", "id-only"), \
         patch.object(adzuna.config, "ADZUNA_APP_KEY", ""):
        gap = adzuna.credential_gap()
        assert gap is not None
        assert "app key is missing" in gap
        assert "your_app_id:your_app_key" in gap

    with patch.object(adzuna.config, "ADZUNA_APP_ID", ""), \
         patch.object(adzuna.config, "ADZUNA_APP_KEY", "key-only"):
        gap = adzuna.credential_gap()
        assert gap is not None
        assert "ADZUNA_APP_ID is blank" in gap

    with patch.object(adzuna.config, "ADZUNA_APP_ID", "id"), \
         patch.object(adzuna.config, "ADZUNA_APP_KEY", "key"):
        assert adzuna.credential_gap() is None


@patch.object(adzuna.config, "ADZUNA_APP_ID", "id")
@patch.object(adzuna.config, "ADZUNA_APP_KEY", "key")
def test_search_returns_results():
    with patch("gisjobs.adzuna.httpx.get", return_value=_resp({"results": [WORCESTER]})):
        assert len(adzuna.search("GIS", "Boston, MA", distance_km=100)) == 1


@patch.object(adzuna.config, "ADZUNA_APP_ID", "id")
@patch.object(adzuna.config, "ADZUNA_APP_KEY", "key")
def test_search_degrades_on_http_error():
    """A dead query must not abort a refresh."""
    with patch("gisjobs.adzuna.httpx.get", side_effect=httpx.HTTPError("429")):
        assert adzuna.search("GIS", "Boston, MA", distance_km=100) == []


@patch.object(adzuna.config, "ADZUNA_APP_ID", "id")
@patch.object(adzuna.config, "ADZUNA_APP_KEY", "key")
def test_search_survives_malformed_payload():
    with patch("gisjobs.adzuna.httpx.get", return_value=_resp({"results": "nope"})):
        assert adzuna.search("GIS", "Boston, MA", distance_km=100) == []


# --- Field accessors ----------------------------------------------------------

def test_location_prefers_area_hierarchy_over_display_name():
    """display_name is "Worcester, Worcester County" — it names no state.

    Without the area hierarchy the state can't be resolved, and a job with no
    state is dropped by the New England scope filter.
    """
    assert adzuna.location_text(WORCESTER) == "Worcester, Massachusetts"


def test_location_falls_back_to_display_name():
    raw = {"location": {"display_name": "Boston, MA"}}
    assert adzuna.location_text(raw) == "Boston, MA"


def test_location_state_only_when_area_is_shallow():
    raw = {"location": {"area": ["US", "Vermont"], "display_name": "Vermont"}}
    assert adzuna.location_text(raw) == "Vermont"


def test_location_missing_is_empty():
    assert adzuna.location_text({}) == ""


def test_field_accessors():
    assert adzuna.title(WORCESTER) == "GIS SUPPORT TECHNICIAN"
    assert adzuna.employer(WORCESTER) == "City of Worcester"
    assert adzuna.salary(WORCESTER) == (62800, 76540)
    assert adzuna.posted_date(WORCESTER) == "2026-07-09"
    assert adzuna.contract_type(WORCESTER) == "permanent"


def test_salary_missing_is_none():
    assert adzuna.salary({}) == (None, None)


def test_employer_missing_is_empty():
    assert adzuna.employer({}) == ""


# --- Canonical tracing --------------------------------------------------------

def test_resolve_canonical_returns_final_employer_url():
    r = MagicMock()
    r.url = httpx.URL("https://www.governmentjobs.com/careers/worcester/jobs/4812")
    with patch("gisjobs.adzuna.httpx.get", return_value=r):
        assert adzuna.resolve_canonical("https://www.adzuna.com/land/ad/1") == (
            "https://www.governmentjobs.com/careers/worcester/jobs/4812"
        )


def test_resolve_canonical_rejects_a_redirect_that_stayed_on_adzuna():
    r = MagicMock()
    r.url = httpx.URL("https://www.adzuna.com/land/ad/1")
    with patch("gisjobs.adzuna.httpx.get", return_value=r):
        assert adzuna.resolve_canonical("https://www.adzuna.com/land/ad/1") is None


def test_resolve_canonical_none_on_network_failure():
    with patch("gisjobs.adzuna.httpx.get", side_effect=httpx.HTTPError("timeout")):
        assert adzuna.resolve_canonical("https://www.adzuna.com/land/ad/1") is None


def test_resolve_many_maps_each_input():
    with patch("gisjobs.adzuna.resolve_canonical", side_effect=lambda u: u + "#final"):
        out = adzuna.resolve_many(["a", "b"])
    assert out == {"a": "a#final", "b": "b#final"}


def test_resolve_many_empty():
    assert adzuna.resolve_many([]) == {}


# --- Extraction ---------------------------------------------------------------

def _cand(**kw):
    base = dict(
        source_url="https://www.adzuna.com/land/ad/5012345678",
        source_type=SourceType.AGGREGATOR,
        ats_vendor="adzuna",
        payload=WORCESTER,
        raw_title="GIS SUPPORT TECHNICIAN",
    )
    base.update(kw)
    return Candidate(**base)


def test_extract_builds_a_new_england_job():
    job = _extract_adzuna(_cand(
        canonical_url="https://www.governmentjobs.com/careers/worcester/jobs/4812",
        source_type=SourceType.EMPLOYER,
    ))
    assert job is not None
    assert job.employer == "City of Worcester"
    assert job.state == "MA", "state must survive — the scope filter depends on it"
    assert job.salary_min == 62800 and job.salary_max == 76540
    assert job.remote is False
    assert job.source_type == SourceType.EMPLOYER


def test_extract_keeps_the_job_when_the_trace_failed():
    """An unresolved redirect must not delete a real New England job.

    It stays aggregator-only with no canonicalUrl, so the trust scorer marks
    it untraceable — honest, and still applyable via the source link.
    """
    job = _extract_adzuna(_cand(canonical_url=None))
    assert job is not None
    assert job.canonical_url is None
    assert job.source_type == SourceType.AGGREGATOR
    assert job.state == "MA"


def test_extract_requires_a_title():
    assert _extract_adzuna(_cand(payload={}, raw_title=None)) is None


def test_extract_strips_markup_from_description():
    raw = {**WORCESTER, "description": "<p>Maintain the <b>GIS</b></p>"}
    job = _extract_adzuna(_cand(payload=raw))
    assert "<" not in job.description


@pytest.mark.parametrize("query", __import__("gisjobs.config", fromlist=["x"]).ADZUNA_QUERIES)
def test_every_configured_query_is_well_formed(query):
    what, where, distance = query
    assert what and where
    assert 1 <= distance <= 200


# --- End-to-end: does a New England job actually survive to export? -----------

def test_new_england_municipal_job_survives_the_whole_pipeline(tmp_path):
    """The regression this whole source exists to prevent.

    Board enumeration yields ~zero on-site New England jobs, so a municipal
    posting must make it through discover -> resolve -> extract -> scope ->
    export with its state intact. If any stage drops it, the tool is back to
    showing only remote work.
    """
    import gisjobs.pipeline as pipeline
    from gisjobs import config as cfg

    with patch.object(cfg, "ADZUNA_APP_ID", "id"), \
         patch.object(cfg, "ADZUNA_APP_KEY", "key"), \
         patch.object(cfg, "USAJOBS_API_KEY", ""), \
         patch.object(cfg, "FIRECRAWL_API_KEY", ""), \
         patch.object(cfg, "ADZUNA_QUERIES", [("GIS", "Boston, MA", 100)]), \
         patch("gisjobs.adzuna.search", return_value=[WORCESTER]), \
         patch("gisjobs.adzuna.resolve_canonical",
               return_value="https://www.governmentjobs.com/careers/worcester/jobs/4812"), \
         patch("gisjobs.atsboards.fetch_board", return_value=()), \
         patch("gisjobs.remoteboards.discover_remote_boards", return_value=[]), \
         patch("gisjobs.freeapis.discover_free_apis", return_value=[]), \
         patch("gisjobs.nicheboards.discover_niche_boards", return_value=[]), \
         patch("gisjobs.ravensroles.discover_ravens_roles", return_value=[]), \
         patch("gisjobs.apifyjobs.discover_apify_jobs", return_value=[]):

        jobs = pipeline.refresh(
            limit=25,
            jobs_path=str(tmp_path / "jobs.json"),
            meta_path=str(tmp_path / "meta.json"),
            queue_path=str(tmp_path / "queue.json"),
            apps_path=str(tmp_path / "applications.json"),
        )

    worcester = [j for j in jobs if j.employer == "City of Worcester"]
    assert worcester, "the New England municipal job must survive to export"
    job = worcester[0]
    assert job.state == "MA"
    assert job.remote is False
    assert job.salary_min == 62800
    # Traced off the aggregator to the employer's own posting.
    assert job.canonical_url and "adzuna" not in job.canonical_url

    meta = json.loads((tmp_path / "meta.json").read_text())
    assert meta["newEnglandCount"] >= 1, "meta must report the New England hit"
    # Exactly one MA when Raven's Roles / Apify / Muse are mocked off — the
    # Worcester Adzuna hit. Use >= so extra mocked MA jobs don't flake CI.
    assert meta["byState"].get("MA", 0) >= 1


# --- Credential diagnostics ---------------------------------------------------
# A mistyped key otherwise looks exactly like "New England has no jobs".

@pytest.fixture(autouse=True)
def _reset_credential_latch():
    adzuna.reset_credential_state()
    yield
    adzuna.reset_credential_state()


@patch.object(adzuna.config, "ADZUNA_APP_ID", "id")
@patch.object(adzuna.config, "ADZUNA_APP_KEY", "wrong")
def test_rejected_credentials_are_flagged_not_swallowed():
    r = MagicMock()
    r.status_code = 401
    with patch("gisjobs.adzuna.httpx.get", return_value=r):
        assert adzuna.search("GIS", "Boston, MA", distance_km=100) == []
    assert adzuna.credentials_rejected() is True


@patch.object(adzuna.config, "ADZUNA_APP_ID", "id")
@patch.object(adzuna.config, "ADZUNA_APP_KEY", "key")
def test_a_normal_failure_is_not_reported_as_a_bad_credential():
    with patch("gisjobs.adzuna.httpx.get", side_effect=httpx.HTTPError("timeout")):
        adzuna.search("GIS", "Boston, MA", distance_km=100)
    assert adzuna.credentials_rejected() is False


def test_preflight_reports_missing_credentials():
    with patch.object(adzuna.config, "ADZUNA_APP_ID", ""), \
         patch.object(adzuna.config, "ADZUNA_APP_KEY", ""):
        ok, msg = adzuna.preflight()
    assert ok is False
    assert "ADZUNA_APP_ID" in msg and "ADZUNA_APP_KEY" in msg


@patch.object(adzuna.config, "ADZUNA_APP_ID", "id")
@patch.object(adzuna.config, "ADZUNA_APP_KEY", "typo")
def test_preflight_names_a_typo_as_the_likely_cause():
    r = MagicMock()
    r.status_code = 403
    with patch("gisjobs.adzuna.httpx.get", return_value=r):
        ok, msg = adzuna.preflight()
    assert ok is False
    assert "REJECTED" in msg and "typo" in msg


@patch.object(adzuna.config, "ADZUNA_APP_ID", "id")
@patch.object(adzuna.config, "ADZUNA_APP_KEY", "key")
def test_preflight_confirms_working_credentials():
    r = MagicMock()
    r.status_code = 200
    r.json.return_value = {"count": 174, "results": []}
    with patch("gisjobs.adzuna.httpx.get", return_value=r):
        ok, msg = adzuna.preflight()
    assert ok is True and "174" in msg


@patch.object(adzuna.config, "ADZUNA_APP_ID", "id")
@patch.object(adzuna.config, "ADZUNA_APP_KEY", "key")
def test_doctor_returns_false_when_adzuna_is_broken(capsys):
    import gisjobs.pipeline as pipeline
    r = MagicMock()
    r.status_code = 401
    with patch("gisjobs.adzuna.httpx.get", return_value=r):
        assert pipeline.run_doctor() is False
    out = capsys.readouterr().out
    assert "New England" in out, "doctor must explain what breaks"
