"""Starter tests for the trust scorer — written before the implementation (TDD).

These encode the INTENT from PLAN.md. They will FAIL (NotImplementedError) until
``score.py`` is built — that's the red state you start from. They pin the two
anchor cases: a verified ATS job should score high; an obvious scam should score
low with the right reason codes. Adjust thresholds/signal shape as you implement;
the *behavior* is what matters, not the exact numbers.
"""

from __future__ import annotations

from gisjobs.models import Job, SourceType
from gisjobs.score import score_job


def _job(**overrides) -> Job:
    base = dict(
        id="t1",
        title="GIS Analyst",
        employer="Acme Geo",
        sourceUrl="https://example.com/j",
        sourceType=SourceType.ATS,
        firstSeen="2026-01-01T00:00:00Z",
        trustScore=0,
    )
    base.update(overrides)
    return Job(**base)


def test_verified_ats_job_scores_high():
    job = _job(
        canonicalUrl="https://boards.greenhouse.io/acme/jobs/123",
        sourceType=SourceType.ATS,
        atsVendor="greenhouse",
    )
    signals = {"domain_age_days": 3000, "contact_email": None, "redflags": []}
    score, reasons = score_job(job, signals)
    assert score >= 70
    assert any(r.code == "verified_source" and r.polarity == "pos" for r in reasons)


def test_obvious_scam_scores_low():
    job = _job(sourceType=SourceType.AGGREGATOR, canonicalUrl=None)
    signals = {
        "domain_age_days": 5,                       # brand-new domain
        "contact_email": "hr.recruiter@gmail.com",  # free email
        "redflags": ["upfront_fee", "wire_transfer"],
    }
    score, reasons = score_job(job, signals)
    assert score <= 30
    codes = {r.code for r in reasons}
    assert "new_domain" in codes
    assert "free_email_contact" in codes


def test_gov_source_scores_high():
    job = _job(
        sourceType=SourceType.GOV,
        canonicalUrl="https://www.usajobs.gov/job/123",
    )
    score, reasons = score_job(job, {})
    assert score >= 70
    assert any(r.code == "gov_source" for r in reasons)


def test_missing_signals_are_neutral():
    """No enrichment at all -> only provenance moves the needle."""
    job = _job(canonicalUrl="https://jobs.lever.co/acme/1", atsVendor="lever")
    score, reasons = score_job(job, {})
    assert score == 80  # 50 base + 30 verified_source
    assert [r.code for r in reasons] == ["verified_source"]


def test_score_clamps_to_zero():
    job = _job(sourceType=SourceType.AGGREGATOR, canonicalUrl=None)
    signals = {
        "domain_age_days": 1,
        "contact_email": "x@yahoo.com",
        "redflags": ["upfront_fee", "wire_transfer", "pii_early", "buy_equipment"],
        "llm_scam": True,
    }
    score, reasons = score_job(job, signals)
    assert score == 0
    # ...but the reasons keep their true weights for the UI
    assert sum(r.weight for r in reasons) < -50


def test_every_redflag_gets_its_own_reason():
    job = _job(canonicalUrl="https://boards.greenhouse.io/acme/jobs/1")
    score, reasons = score_job(job, {"redflags": ["upfront_fee", "something_novel"]})
    codes = {r.code for r in reasons}
    assert {"redflag_upfront_fee", "redflag_something_novel"} <= codes
    assert all(r.polarity == "neg" for r in reasons if r.code.startswith("redflag_"))


def test_positive_content_signals():
    job = _job(
        canonicalUrl="https://boards.greenhouse.io/acme/jobs/1",
        salaryMin=70000,
        salaryMax=95000,
        description="x" * 400,
    )
    _, reasons = score_job(job, {})
    codes = {r.code for r in reasons}
    assert {"has_salary", "detailed"} <= codes


def test_llm_verdicts_adjust_score():
    job = _job(canonicalUrl="https://boards.greenhouse.io/acme/jobs/1")
    flagged, r1 = score_job(job, {"llm_scam": True})
    cleared, r2 = score_job(job, {"llm_scam": False})
    unknown, _ = score_job(job, {"llm_scam": None})
    assert flagged < unknown < cleared
    assert any(r.code == "llm_flag" for r in r1)
    assert any(r.code == "llm_clear" for r in r2)
