"""Data contract for GIS Jobs Atlas.

A single :class:`Job` record is the ONLY interface between the pipeline and the
web app. The pipeline produces a list of these and writes them to
``web/public/data/jobs.json``; the Next.js app reads them back.

Field *aliases* keep Python idiomatic (snake_case) while the emitted JSON is
camelCase to match ``web/lib/types.ts``. Serialize with
``model_dump(by_alias=True)``.

See PLAN.md -> "The data contract" and docs/data-contract.md.
"""

from __future__ import annotations

import hashlib
from enum import Enum

from pydantic import BaseModel, ConfigDict, Field


def make_job_id(
    canonical_url: str | None, employer: str, title: str, state: str | None
) -> str:
    """Stable 12-hex-char id: hash of canonicalUrl, falling back to
    employer+title+state (see the contract comment in docs/data-contract.md)."""
    basis = canonical_url or f"{employer.lower()}|{title.lower()}|{state or ''}"
    return hashlib.sha1(basis.encode()).hexdigest()[:12]


class Category(str, Enum):
    GIS = "gis"
    REMOTE_SENSING = "remote_sensing"
    CARTOGRAPHY = "cartography"
    SURVEYING = "surveying"
    SPATIAL_DS = "spatial_ds"
    GEO_DEV = "geo_dev"
    # Non-geo lanes from the real search (docs/search-profile.md): Max's R3
    # data-analyst lane and the planning/environmental/transportation lane.
    DATA_ANALYTICS = "data_analytics"
    PLANNING_ENV = "planning_environment"
    # Emergency management is a documented lane in its own right, not a
    # footnote of planning: B.S. Homeland Security (Intelligence Analysis),
    # 10 FEMA ICS certifications, Red Cross disaster planning.
    EMERGENCY_MGMT = "emergency_management"
    # Utilities run on GIS — network/asset data, outage management, damage
    # assessment, vegetation management, fiber routing. The domain hires
    # geospatial skills constantly without putting "GIS" in every title.
    UTILITIES = "utilities"
    # AI / LLM / SaaS / full-stack — Max's R4 lane (howe2math SaaS, TappyMaps,
    # heavy LLM tooling). Engineering titles only; sales SaaS stays excluded.
    AI_SOFTWARE = "ai_software"
    OTHER = "other"


class SourceType(str, Enum):
    EMPLOYER = "employer"
    ATS = "ats"
    BOARD = "board"
    GOV = "gov"
    AGGREGATOR = "aggregator"


class ApplyStatus(str, Enum):
    """Personal apply-pipeline status for the 7-day sprint."""

    NEW = "new"
    QUEUED = "queued"
    APPLIED = "applied"
    SKIPPED = "skipped"
    REJECTED = "rejected"


class TrustReason(BaseModel):
    """One human-readable factor in a job's trust score."""

    code: str       # machine code, e.g. "verified_source"
    label: str      # human label, e.g. "Verified on employer ATS"
    polarity: str   # "pos" | "neg"
    weight: int     # signed points contributed


# Worth reasons reuse the same shape as trust reasons (code/label/polarity/weight).
WorthReason = TrustReason


class Candidate(BaseModel):
    """A raw discovery hit, before resolution/extraction. (Internal use.)"""

    source_url: str
    source_type: SourceType = SourceType.AGGREGATOR
    raw_title: str | None = None
    raw_snippet: str | None = None
    # filled in by resolve.py
    canonical_url: str | None = None
    ats_vendor: str | None = None
    # Filled in by ATS board discovery, which knows the board a posting came
    # from. Not always recoverable from the URL: employers can point their
    # Greenhouse board at a custom career site (Esri publishes
    # "esri.com/careers/{id}?gh_jid={id}", which names neither board nor id in
    # a parseable position), so extraction trusts these over URL parsing.
    ats_slug: str | None = None
    ats_posting_id: str | None = None
    # Remote job boards return the full record inline with the listing, so
    # extraction can build the Job without another fetch. None for sources
    # that require a detail request.
    payload: dict | None = None


class Job(BaseModel):
    """A resolved, enriched, trust-scored posting — the contract record."""

    model_config = ConfigDict(populate_by_name=True)

    id: str
    title: str
    employer: str
    category: Category = Category.OTHER

    source_url: str = Field(alias="sourceUrl")
    canonical_url: str | None = Field(default=None, alias="canonicalUrl")
    source_type: SourceType = Field(alias="sourceType")
    ats_vendor: str | None = Field(default=None, alias="atsVendor")

    city: str | None = None
    state: str | None = None          # 2-letter USPS; None when remote/unknown
    # ISO-3166-1 alpha-2 ("US", "FI", "GB"); None = unknown. Non-US on-site
    # roles are out of scope (Max cannot relocate) but non-US *remote*
    # employers are wanted — the globe view pins them by this field.
    country: str | None = None
    location_label: str | None = Field(default=None, alias="locationLabel")
    lat: float | None = None
    lng: float | None = None
    remote: bool = False
    # "full_time" | "part_time" | "contract" | "freelance" | "internship" |
    # "temporary" | None. Contract/one-off remote projects are explicitly
    # in-scope for this hunt.
    employment_type: str | None = Field(default=None, alias="employmentType")

    salary_min: int | None = Field(default=None, alias="salaryMin")
    salary_max: int | None = Field(default=None, alias="salaryMax")
    posted_date: str | None = Field(default=None, alias="postedDate")
    first_seen: str = Field(alias="firstSeen")

    description: str = ""
    trust_score: int = Field(alias="trustScore")
    trust_reasons: list[TrustReason] = Field(default_factory=list, alias="trustReasons")

    # Personal apply-pipeline fields (7-day sprint).
    worth_score: int = Field(default=0, alias="worthScore")
    worth_reasons: list[WorthReason] = Field(default_factory=list, alias="worthReasons")
    apply_status: ApplyStatus = Field(default=ApplyStatus.NEW, alias="applyStatus")
    applied_at: str | None = Field(default=None, alias="appliedAt")
    notes: str | None = None
