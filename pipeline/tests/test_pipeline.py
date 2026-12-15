"""End-to-end wiring test: discover -> resolve -> extract -> geocode -> score
-> worth -> scope -> dedupe -> export, with network stages replaced by fixtures.
"""

from __future__ import annotations

import json

import gisjobs.pipeline as pipeline
from gisjobs.models import Candidate, Job, SourceType
from gisjobs.score import detect_redflags


def _fake_discover(limit: int = 50, scope: bool = True) -> list[Candidate]:
    return [
        # same ATS job discovered twice with different tracking params
        Candidate(source_url="https://jobs.lever.co/acmegeo/123?utm_source=indeed",
                  raw_title="GIS Analyst"),
        Candidate(source_url="https://jobs.lever.co/acmegeo/123?utm_source=linkedin",
                  raw_title="GIS Analyst"),
        # gov posting in New England
        Candidate(source_url="https://www.usajobs.gov/job/789", raw_title="Cartographer"),
        # remote GIS role (in scope even if state is elsewhere)
        Candidate(source_url="https://boards.greenhouse.io/remoteco/jobs/456",
                  raw_title="Geospatial Engineer"),
        # out-of-scope on-site (CA) — should be filtered by scope
        Candidate(source_url="https://jobs.lever.co/calgeo/999", raw_title="GIS Tech CA"),
        # aggregator-only scam-looking posting (remote so it survives scope,
        # then scores low on trust/worth)
        Candidate(source_url="https://www.indeed.com/viewjob?jk=1", raw_title="GIS Tech"),
    ]


def _fake_extract(cand: Candidate) -> Job | None:
    url = cand.source_url
    if "123" in url:
        key = "123"
    elif "789" in url:
        key = "789"
    elif "456" in url:
        key = "456"
    elif "999" in url:
        key = "999"
    elif "jk=1" in url:
        key = "1"
    else:
        return None

    specs = {
        "123": dict(
            title="GIS Analyst", employer="Acme Geo", city="Boston", state="MA",
            remote=False,
            description="We are hiring a geospatial professional. " * 20,
        ),
        "789": dict(
            title="Cartographer", employer="USGS", city="Boston", state="MA",
            remote=False,
            description="Federal cartography role. " * 20,
        ),
        "456": dict(
            title="Geospatial Engineer", employer="Remote Co", city=None, state=None,
            remote=True,
            description="Fully remote geospatial engineering. " * 20,
        ),
        "999": dict(
            title="GIS Technician", employer="Cal Geo", city="Redlands", state="CA",
            remote=False,
            description="On-site California GIS tech. " * 20,
        ),
        "1": dict(
            title="GIS Technician", employer="Quick Cash LLC", city=None, state=None,
            remote=True,
            description=(
                "Easy money! Just pay the $50 training fee and contact us on Telegram only."
            ),
        ),
    }
    s = specs[key]
    return Job(
        id="pending",
        title=s["title"],
        employer=s["employer"],
        sourceUrl=cand.source_url,
        canonicalUrl=cand.canonical_url,
        sourceType=cand.source_type,
        atsVendor=cand.ats_vendor,
        city=s["city"],
        state=s["state"],
        remote=s["remote"],
        firstSeen="2026-08-01T00:00:00Z",
        description=s["description"],
        trustScore=0,
    )


def test_refresh_end_to_end(tmp_path, monkeypatch):
    monkeypatch.setattr(pipeline, "discover", _fake_discover)
    monkeypatch.setattr(pipeline, "extract", _fake_extract)
    jobs_path = tmp_path / "jobs.json"
    meta_path = tmp_path / "meta.json"
    queue_path = tmp_path / "queue.json"
    apps_path = tmp_path / "applications.json"

    jobs = pipeline.refresh(
        limit=10,
        jobs_path=str(jobs_path),
        meta_path=str(meta_path),
        queue_path=str(queue_path),
        apps_path=str(apps_path),
    )

    # URL-dedupe + scope: CA on-site dropped; Lever dup collapsed.
    # Remaining: Acme (MA), USGS (MA), Remote Co, Quick Cash (remote scam)
    assert len(jobs) == 4
    by_employer = {j.employer: j for j in jobs}
    assert "Cal Geo" not in by_employer

    ats = by_employer["Acme Geo"]
    assert ats.canonical_url == "https://jobs.lever.co/acmegeo/123"
    assert ats.state == "MA"
    assert ats.worth_score >= 60
    assert ats.trust_score >= 70
    assert len(ats.id) == 12 and ats.id != "pending"

    gov = by_employer["USGS"]
    assert gov.source_type == SourceType.GOV
    assert gov.trust_score >= 70

    remote = by_employer["Remote Co"]
    assert remote.remote is True
    assert remote.worth_score >= 50

    scam = by_employer["Quick Cash LLC"]
    assert scam.canonical_url is None
    assert scam.trust_score < 30
    codes = {r.code for r in scam.trust_reasons}
    assert "untraceable" in codes
    assert "redflag_upfront_fee" in codes
    assert "redflag_offplatform_contact" in codes

    meta = json.loads(meta_path.read_text())
    assert meta["total"] == 4
    assert meta["scope"] == "new_england_plus_remote_worldwide"
    assert meta["byState"]["MA"] == 2
    assert meta["remoteCount"] >= 2
    assert len(json.loads(jobs_path.read_text())) == 4
    assert queue_path.exists()


def test_detect_redflags_hits():
    text = (
        "Pay a small registration fee to start. We pay via wire transfer. "
        "Message us on WhatsApp only. Send your bank account before the interview."
    )
    flags = set(detect_redflags(text))
    assert {"upfront_fee", "wire_transfer", "offplatform_contact", "pii_early"} <= flags


def test_detect_redflags_clean_posting():
    text = (
        "We seek a GIS Analyst with experience in ArcGIS Pro and PostGIS. "
        "Salary $70,000-$90,000. Benefits include health insurance and 401(k). "
        "Apply on our careers site with a resume and cover letter."
    )
    assert detect_redflags(text) == []


def test_detect_redflags_empty():
    assert detect_redflags("") == []


# --- Hybrid is not remote ----------------------------------------------------

def test_hybrid_title_with_a_state_is_not_remote():
    from gisjobs.pipeline import hybrid_at_a_place
    assert hybrid_at_a_place(
        "GIS Analyst (Research Analyst 3) – Hybrid Remote Work Opportunity", "Salem, OR", "OR", "US"
    )
    assert hybrid_at_a_place("GIS Analyst", "Hybrid - Boston, MA", "MA", "US")


def test_hybrid_rule_leaves_real_remote_alone():
    from gisjobs.pipeline import hybrid_at_a_place
    assert not hybrid_at_a_place("GIS Analyst", "Remote", None, None)
    assert not hybrid_at_a_place("GIS Analyst (Remote or Hybrid)", "Denver, CO", "CO", "US")
    assert not hybrid_at_a_place("GIS Analyst – Fully Remote, hybrid optional", "Austin, TX", "TX", "US")
    assert not hybrid_at_a_place("Hybrid Cloud GIS Engineer", "Remote", None, None)