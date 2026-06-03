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
