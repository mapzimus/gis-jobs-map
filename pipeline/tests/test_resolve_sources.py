"""Resolution rules for registry rows and aggregator apply links."""

from __future__ import annotations

from gisjobs.models import Candidate, SourceType
from gisjobs.resolve import resolve


def test_registry_rows_are_canonical_whatever_the_host():
    city = Candidate(
        source_url="https://www.worcesterma.gov/human-resources/employment-opportunities/gis-analyst/48901",
        source_type=SourceType.ATS, ats_vendor="html", ats_slug="worcester", ats_posting_id="x",
        canonical_url="https://www.worcesterma.gov/human-resources/employment-opportunities/gis-analyst/48901",
    )
    jibe = Candidate(
        source_url="https://careers.trccompanies.com/jobs/26711", source_type=SourceType.ATS,
        ats_vendor="jibe", ats_slug="careers.trccompanies.com", ats_posting_id="26711",
        canonical_url="https://careers.trccompanies.com/jobs/26711",
    )
    [c1, c2] = resolve([city, jibe])
    assert c1.source_type == SourceType.ATS and c1.ats_vendor == "html"
    assert c1.canonical_url.startswith("https://www.worcesterma.gov/")
    assert c2.source_type == SourceType.ATS and c2.ats_vendor == "jibe"


def test_aggregator_apply_link_is_not_canonical():
    jooble = Candidate(
        source_url="https://jooble.org/away/123?p=1", source_type=SourceType.AGGREGATOR,
        ats_vendor="jooble", canonical_url="https://jooble.org/away/123?p=1",
        raw_title="GIS Analyst", payload={"title": "GIS Analyst", "employer": "Acme"},
    )
    [c] = resolve([jooble])
    assert c.source_type == SourceType.AGGREGATOR
    assert c.canonical_url is None
    assert c.ats_vendor == "jooble"  # payload extraction still works


def test_traced_aggregator_row_becomes_employer_source():
    traced = Candidate(
        source_url="https://jooble.org/away/123", source_type=SourceType.AGGREGATOR,
        ats_vendor="jooble", canonical_url="https://www.landtechinc.com/careers/gis-analyst-2/",
        raw_title="GIS Analyst II", payload={"title": "GIS Analyst II", "employer": "LandTech"},
    )
    [c] = resolve([traced])
    assert c.source_type == SourceType.EMPLOYER
    assert c.canonical_url == "https://www.landtechinc.com/careers/gis-analyst-2"


def test_jobvite_host_is_detected_as_ats():
    cand = Candidate(source_url="https://jobs.jobvite.com/camsyscareers/job/oExIAfwd", source_type=SourceType.AGGREGATOR)
    [c] = resolve([cand])
    assert c.source_type == SourceType.ATS and c.ats_vendor == "jobvite"
