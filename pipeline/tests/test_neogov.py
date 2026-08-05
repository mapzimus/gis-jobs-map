"""Tests for the NeoGov source — pure parsing, no network.

Fixtures mirror the LIVE governmentjobs.com markup captured 2026-08-02:
server-rendered ``job-item`` cards and a schema.org JobPosting ld+json block.
"""

from __future__ import annotations

import json
from unittest.mock import patch

from gisjobs import neogov
from gisjobs.extract import extract
from gisjobs.models import Candidate, SourceType
from gisjobs.neogov import parse_job_posting, parse_search_cards

SEARCH_PAGE = """
<ul>
<li class="job-item" data-job-id="5421684-0" role="presentation">
  <div class="job-item-container">
    <div class="row-fluid job-tile-header">
      <h3><a aria-label="Regional Planner / Program Manager Link" class="job-details-link"
        href="/jobs/5421684-0/regional-planner-program-manager">Regional Planner / Program Manager</a></h3>
    </div>
    <div class="primaryInfo job-organization">Boston Region MPO / CTPS</div>
    <div class="primaryInfo"><span class="job-location">10 Park Plaza Suite 2150 Boston, MA</span> - Flexible/Hybrid</div>
    <div class="primaryInfo">Full-Time | $65,000.00 - $80,000.00 Annually</div>
  </div>
</li>
<li class="job-item" data-job-id="5421498-0" role="presentation">
  <div class="job-item-container">
    <div class="row-fluid job-tile-header">
      <h3><a class="job-details-link" href="/jobs/5421498-0/software-engineer-data-platform">Software Engineer (Data Platform)</a></h3>
    </div>
    <div class="primaryInfo job-organization">Some City</div>
  </div>
</li>
</ul>
"""

JOB_POSTING_PAGE = """
<html><head>
<script type="application/ld+json">
{
 "@context": "https://schema.org/",
 "@type": "JobPosting",
 "title": "Regional Planner / Program Manager",
 "description": "&lt;p&gt;Support the Boston Region MPO with GIS analysis.&lt;/p&gt;",
 "datePosted": "2026-07-22",
 "employmentType": "FULL_TIME",
 "directApply": "True",
 "hiringOrganization": {"@type": "Organization", "name": "Boston Region MPO / CTPS"},
 "jobLocation": {"@type": "Place", "address": {"@type": "PostalAddress",
   "addressLocality": "10 Park Plaza Suite 2150 Boston, MA", "addressRegion": "MA"}},
 "baseSalary": {"@type": "MonetaryAmount", "currency": "USD",
   "value": {"@type": "QuantitativeValue", "minValue": 65000, "maxValue": 80000, "unitText": "YEAR"}},
 "jobLocationType": "TELECOMMUTE"
}
</script>
</head><body>…</body></html>
"""


def test_parse_search_cards_extracts_title_org_and_absolute_url():
    cards = parse_search_cards(SEARCH_PAGE)
    assert cards[0] == (
        "https://www.governmentjobs.com/jobs/5421684-0/regional-planner-program-manager",
        "Regional Planner / Program Manager",
        "Boston Region MPO / CTPS",
    )
    assert len(cards) == 2  # gating happens later, parsing keeps everything


def test_parse_job_posting_reads_schema_org_block():
    rec = parse_job_posting(JOB_POSTING_PAGE)
    assert rec is not None
    assert rec["org"] == "Boston Region MPO / CTPS"
    assert rec["salary_min"] == 65000 and rec["salary_max"] == 80000
    assert rec["employment_type"] == "full_time"
    assert rec["posted_date"] == "2026-07-22"
    assert rec["region"] == "MA"
    assert rec["remote"] is True  # TELECOMMUTE (hybrid) flag


def test_parse_job_posting_ignores_hourly_salaries():
    hourly = JOB_POSTING_PAGE.replace('"unitText": "YEAR"', '"unitText": "HOUR"')
    rec = parse_job_posting(hourly)
    assert rec is not None
    assert rec["salary_min"] is None and rec["salary_max"] is None


def test_parse_job_posting_none_when_no_jobposting():
    assert parse_job_posting("<html><body>no structured data</body></html>") is None


def test_discover_neogov_gates_titles_before_detail_fetch():
    """The Software Engineer card must never cost a detail request."""
    fetched: list[str] = []

    def fake_search(_):
        return parse_search_cards(SEARCH_PAGE)

    def fake_detail(url):
        fetched.append(url)
        return parse_job_posting(JOB_POSTING_PAGE)

    with patch.object(neogov, "_fetch_search", side_effect=fake_search), \
         patch.object(neogov, "_fetch_detail", side_effect=fake_detail), \
         patch.object(neogov.config, "NEOGOV_SEARCHES", [("gis", "Massachusetts")]):
        cands = neogov.discover_neogov(10)

    assert len(cands) == 1
    assert len(fetched) == 1, "irrelevant titles must not be detail-fetched"
    [cand] = cands
    assert cand.source_type == SourceType.GOV
    assert cand.ats_vendor == "neogov"
    assert cand.canonical_url == cand.source_url
    assert cand.payload["salary_min"] == 65000


def test_extract_neogov_builds_ma_job_from_payload():
    payload = parse_job_posting(JOB_POSTING_PAGE)
    cand = Candidate(
        source_url="https://www.governmentjobs.com/jobs/5421684-0/regional-planner-program-manager",
        source_type=SourceType.GOV,
        ats_vendor="neogov",
        canonical_url="https://www.governmentjobs.com/jobs/5421684-0/regional-planner-program-manager",
        raw_title="Regional Planner / Program Manager",
        payload=payload,
    )
    job = extract(cand)
    assert job is not None
    assert job.state == "MA" and job.country == "US"
    assert job.employer == "Boston Region MPO / CTPS"
    assert job.salary_min == 65000
    assert "GIS analysis" in job.description  # unescaped + stripped
    assert job.source_type == SourceType.GOV
