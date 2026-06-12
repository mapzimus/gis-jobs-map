"""End-to-end wiring test: discover -> resolve -> extract -> geocode -> score
-> dedupe -> export, with the two not-yet-built network stages (discover,
extract) replaced by fixtures. Proves the glue works before the scrapers exist.

Also covers ``detect_redflags`` (scoring Layer 2's content scan).
"""

from __future__ import annotations

import json

import gisjobs.pipeline as pipeline
from gisjobs.models import Candidate, Job, SourceType
from gisjobs.score import detect_redflags


def _fake_discover(limit: int = 50) -> list[Candidate]:
    return [
        # same ATS job discovered twice with different tracking params
        Candidate(source_url="https://jobs.lever.co/acmegeo/123?utm_source=indeed",
                  raw_title="GIS Analyst"),
        Candidate(source_url="https://jobs.lever.co/acmegeo/123?utm_source=linkedin",
                  raw_title="GIS Analyst"),
        # gov posting
        Candidate(source_url="https://www.usajobs.gov/job/789", raw_title="Cartographer"),
        # aggregator-only scam-looking posting
        Candidate(source_url="https://www.indeed.com/viewjob?jk=1", raw_title="GIS Tech"),
    ]


def _fake_extract(cand: Candidate) -> Job | None:
    titles = {"123": "GIS Analyst", "789": "Cartographer", "1": "GIS Technician"}
    key = cand.source_url.rstrip("/").split("/")[-1].split("?")[0].replace("viewjob?jk=", "")
    if key not in titles and "jk=1" in cand.source_url:
        key = "1"
    descriptions = {
        "1": "Easy money! Just pay the $50 training fee and contact us on Telegram only.",
    }
    cities = {"123": "Denver", "789": "Washington", "1": None}
    states = {"123": "CO", "789": "DC", "1": None}
    return Job(
        id="pending",
        title=titles[key],
        employer={"123": "Acme Geo", "789": "USGS", "1": "Quick Cash LLC"}[key],
        sourceUrl=cand.source_url,
        canonicalUrl=cand.canonical_url,
        sourceType=cand.source_type,
        atsVendor=cand.ats_vendor,
        city=cities[key],
        state=states[key],
        firstSeen="2026-06-01T00:00:00Z",
        description=descriptions.get(key, "We are hiring a geospatial professional. " * 20),
        trustScore=0,
    )


def test_refresh_end_to_end(tmp_path, monkeypatch):
    monkeypatch.setattr(pipeline, "discover", _fake_discover)
    monkeypatch.setattr(pipeline, "extract", _fake_extract)
    jobs_path, meta_path = tmp_path / "jobs.json", tmp_path / "meta.json"

    jobs = pipeline.refresh(limit=10, jobs_path=str(jobs_path), meta_path=str(meta_path))

    # URL-dedupe collapsed the doubled lever posting: 4 candidates -> 3 jobs
    assert len(jobs) == 3
    by_employer = {j.employer: j for j in jobs}

    ats = by_employer["Acme Geo"]
    assert ats.canonical_url == "https://jobs.lever.co/acmegeo/123"
    assert ats.state == "CO"
    assert 39 < ats.lat < 40.5          # precise Denver pin, not the CO centroid
    assert ats.trust_score >= 70
    assert len(ats.id) == 12 and ats.id != "pending"

    gov = by_employer["USGS"]
    assert gov.source_type == SourceType.GOV
    assert gov.trust_score >= 70

    scam = by_employer["Quick Cash LLC"]
    assert scam.canonical_url is None
    assert scam.trust_score < 30
    codes = {r.code for r in scam.trust_reasons}
    assert "untraceable" in codes
    assert "redflag_upfront_fee" in codes
    assert "redflag_offplatform_contact" in codes

    # the contract files exist and agree with the job list
    meta = json.loads(meta_path.read_text())
    assert meta["total"] == 3
    assert meta["byState"] == {"CO": 1, "DC": 1}
    assert len(json.loads(jobs_path.read_text())) == 3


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
