"""Tests for personal worth scoring (apply-queue ranking)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from gisjobs.models import Category, Job, SourceType
from gisjobs.worth import score_worth


def _job(**overrides) -> Job:
    base = dict(
        id="t1",
        title="GIS Analyst",
        employer="Acme Geo",
        category=Category.GIS,
        sourceUrl="https://example.com/j",
        canonicalUrl="https://boards.greenhouse.io/acme/jobs/1",
        sourceType=SourceType.ATS,
        atsVendor="greenhouse",
        state="MA",
        remote=False,
        firstSeen="2026-08-01T00:00:00Z",
        description="A solid GIS role. " * 40,
        trustScore=80,
        postedDate=(datetime.now(timezone.utc) - timedelta(days=3)).isoformat(),
        salaryMin=75000,
        salaryMax=95000,
    )
    base.update(overrides)
    return Job(**base)


def test_ne_verified_gis_role_scores_high():
    score, reasons = score_worth(_job())
    assert score >= 70
    codes = {r.code for r in reasons}
    assert "new_england" in codes
    assert "core_gis" in codes
    assert "verified" in codes


def test_vha_program_analyst_style_no_longer_hits_100():
    """Regression: MA federal admin was worth=100 with zero GIS signal."""
    score, reasons = score_worth(_job(
        title="Management and Program Analyst",
        employer="Veterans Health Administration",
        category=Category.DATA_ANALYTICS,
        sourceType=SourceType.GOV,
        canonicalUrl="https://www.usajobs.gov/job/879386200",
        atsVendor=None,
        state="MA",
        remote=False,
        trustScore=86,
        salaryMin=101375,
        salaryMax=131790,
    ))
    codes = {r.code for r in reasons}
    assert "non_geo_data" in codes
    assert score < 80
    # Real GIS roles must still outrank this.
    gis_score, _ = score_worth(_job())
    assert gis_score > score


def test_ai_saas_lane_scores_as_real_lane():
    """Geospatial AI / LLM keeps the full R4 bonus."""
    score, reasons = score_worth(_job(
        title="Geospatial LLM Engineer",
        employer="Acme AI",
        category=Category.AI_SOFTWARE,
        state="MA",
        remote=False,
        description="Build LLM tooling on top of PostGIS and ArcGIS.",
    ))
    codes = {r.code for r in reasons}
    assert "ai_saas_lane" in codes
    assert score >= 70


def test_pure_ai_engineer_does_not_outrank_gis():
    """Jooble Boston 'AI Engineer' flood must not beat core GIS in the queue."""
    score, reasons = score_worth(_job(
        title="AI Engineer",
        employer="Acme AI",
        category=Category.AI_SOFTWARE,
        state="MA",
        remote=False,
        description="Ship LLM features for a SaaS product. No maps.",
        trustScore=70,
    ))
    codes = {r.code for r in reasons}
    assert "ai_no_geo" in codes
    assert score <= 72
    gis_score, _ = score_worth(_job())
    assert gis_score > score


def test_ne_gis_untraceable_softer_than_generic():
    score, reasons = score_worth(_job(
        canonicalUrl=None,
        sourceType=SourceType.AGGREGATOR,
        title="GIS Technician",
        category=Category.GIS,
        trustScore=50,
    ))
    codes = {r.code for r in reasons}
    assert "untraceable_ne_gis" in codes
    assert "untraceable" not in codes
    assert score >= 50


def test_remote_international_scores_worthwhile():
    score, reasons = score_worth(_job(state=None, remote=True, title="Remote Geospatial Engineer"))
    assert score >= 55
    assert any(r.code == "remote" for r in reasons)


def test_low_trust_untraceable_scores_low():
    score, reasons = score_worth(_job(
        canonicalUrl=None,
        sourceType=SourceType.AGGREGATOR,
        trustScore=20,
        category=Category.OTHER,
        title="Marketing Coordinator",
        salaryMin=None,
        salaryMax=None,
        postedDate=None,
        remote=False,
        state="MA",
    ))
    assert score <= 50
    codes = {r.code for r in reasons}
    assert "trust_low" in codes
    assert "untraceable" in codes
