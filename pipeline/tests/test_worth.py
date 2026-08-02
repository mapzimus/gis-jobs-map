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
