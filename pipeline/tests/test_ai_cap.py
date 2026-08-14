"""Tests for AI/SaaS corpus capping in pipeline balance."""

from __future__ import annotations

from gisjobs.models import Category, Job, SourceType
from gisjobs.pipeline import _cap_ai_software


def _job(i: int, *, title: str, category: Category, worth: int) -> Job:
    return Job(
        id=f"j{i}",
        title=title,
        employer="Acme",
        category=category,
        sourceUrl=f"https://example.com/{i}",
        sourceType=SourceType.AGGREGATOR,
        state="MA",
        remote=False,
        firstSeen="2026-08-01T00:00:00Z",
        trustScore=70,
        worthScore=worth,
        description="Role details. " * 20,
    )


def test_cap_ai_software_prefers_geo_flavored(monkeypatch):
    monkeypatch.setattr("gisjobs.pipeline.config.AI_SOFTWARE_CAP", 2)
    jobs = [
        _job(1, title="GIS Analyst", category=Category.GIS, worth=90),
        _job(2, title="AI Engineer", category=Category.AI_SOFTWARE, worth=84),
        _job(3, title="Geospatial LLM Engineer", category=Category.AI_SOFTWARE, worth=80),
        _job(4, title="Full Stack Engineer", category=Category.AI_SOFTWARE, worth=83),
        _job(5, title="Planner", category=Category.PLANNING_ENV, worth=88),
    ]
    out = _cap_ai_software(jobs)
    titles = {j.title for j in out}
    assert "GIS Analyst" in titles
    assert "Planner" in titles
    assert "Geospatial LLM Engineer" in titles  # geo-flavored kept despite lower worth
    assert "AI Engineer" not in titles or "Full Stack Engineer" not in titles
    assert sum(1 for j in out if j.category == Category.AI_SOFTWARE) == 2


def test_cap_ai_software_noop_under_limit(monkeypatch):
    monkeypatch.setattr("gisjobs.pipeline.config.AI_SOFTWARE_CAP", 10)
    jobs = [
        _job(1, title="AI Engineer", category=Category.AI_SOFTWARE, worth=84),
        _job(2, title="GIS Analyst", category=Category.GIS, worth=90),
    ]
    assert _cap_ai_software(jobs) == jobs
