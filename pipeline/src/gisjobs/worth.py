"""Worth scoring: how worthwhile is this job for the personal NE + remote hunt?

Trust answers "is this real?". Worth answers "should I spend an application on
it this week?". Start at a neutral 40 and clamp to [0, 100]. Every adjustment
appends a :class:`~gisjobs.models.WorthReason` so the queue UI can explain itself.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from .config import MIN_TRUST_FOR_QUEUE, NEW_ENGLAND_STATES
from .models import Category, Job, SourceType, WorthReason

NEUTRAL_BASE = 35

# Location fit
NE_ONSITE = 18
REMOTE_ANYWHERE = 14
NE_REMOTE_HYBRID = 22  # remote + NE state listed

# Trust floor / ceiling contributions
TRUST_HIGH = 12          # trust >= 70
TRUST_OK = 6             # trust >= MIN_TRUST_FOR_QUEUE
TRUST_LOW = -25          # trust < 40

# Role fit
CORE_GIS_CATS = {
    Category.GIS, Category.GEO_DEV, Category.SPATIAL_DS,
    Category.REMOTE_SENSING, Category.CARTOGRAPHY,
}
CORE_CATEGORY = 8
SURVEYING = 4
OTHER_CAT = -8

# Freshness / compensation / provenance
RECENT_DAYS = 21
RECENT = 6
HAS_SALARY = 4
VERIFIED = 6
GOV = 5
UNTRACEABLE = -18

# Title keyword boosts for GIS-adjacent roles that land in Category.OTHER
TITLE_KEYWORDS = (
    "gis", "geospatial", "geo-", "spatial", "cartograph", "lidar",
    "remote sensing", "photogrammetr", "survey", "arcgis", "qgis",
    "postgis", "geodatabase", "mapping",
)
TITLE_MATCH = 5


def score_worth(job: Job) -> tuple[int, list[WorthReason]]:
    """Compute ``(worth_score, worth_reasons)`` for the personal apply queue."""
    reasons: list[WorthReason] = []

    # --- Location fit --------------------------------------------------------
    ne = bool(job.state and job.state.upper() in NEW_ENGLAND_STATES)
    if job.remote and ne:
        reasons.append(_r("ne_remote", "Remote with New England presence", NE_REMOTE_HYBRID))
    elif job.remote:
        reasons.append(_r("remote", "Remote (anywhere, including international)", REMOTE_ANYWHERE))
    elif ne:
        reasons.append(_r("new_england", "On-site / hybrid in New England", NE_ONSITE))

    # --- Trust contribution --------------------------------------------------
    if job.trust_score >= 70:
        reasons.append(_r("trust_high", f"High trust ({job.trust_score})", TRUST_HIGH))
    elif job.trust_score >= MIN_TRUST_FOR_QUEUE:
        reasons.append(_r("trust_ok", f"Acceptable trust ({job.trust_score})", TRUST_OK))
    elif job.trust_score < 40:
        reasons.append(_r("trust_low", f"Low trust ({job.trust_score})", TRUST_LOW))

    # --- Role fit ------------------------------------------------------------
    if job.category in CORE_GIS_CATS:
        reasons.append(_r("core_gis", f"Core GIS category ({job.category.value})", CORE_CATEGORY))
    elif job.category == Category.SURVEYING:
        reasons.append(_r("surveying", "Surveying / geospatial-adjacent", SURVEYING))
    else:
        reasons.append(_r("other_category", "Non-core category", OTHER_CAT))

    title_l = (job.title or "").lower()
    if any(k in title_l for k in TITLE_KEYWORDS):
        reasons.append(_r("title_match", "Title matches GIS / geospatial keywords", TITLE_MATCH))

    # --- Freshness / pay / provenance ----------------------------------------
    if _posted_within(job.posted_date, RECENT_DAYS):
        reasons.append(_r("fresh", f"Posted within {RECENT_DAYS} days", RECENT))

    if job.salary_min is not None or job.salary_max is not None:
        reasons.append(_r("has_salary", "Salary listed", HAS_SALARY))

    if job.source_type == SourceType.GOV:
        reasons.append(_r("gov", "Government posting", GOV))
    elif job.canonical_url and job.source_type in (SourceType.EMPLOYER, SourceType.ATS):
        reasons.append(_r("verified", "Verified employer / ATS source", VERIFIED))
    elif job.canonical_url is None:
        reasons.append(_r("untraceable", "No canonical source — risky to apply", UNTRACEABLE))

    score = NEUTRAL_BASE + sum(r.weight for r in reasons)
    return max(0, min(100, score)), reasons


def _r(code: str, label: str, weight: int) -> WorthReason:
    return WorthReason(
        code=code,
        label=label,
        polarity="pos" if weight >= 0 else "neg",
        weight=weight,
    )


def _posted_within(posted_date: str | None, days: int) -> bool:
    if not posted_date:
        return False
    try:
        posted = datetime.fromisoformat(posted_date.replace("Z", "+00:00"))
    except ValueError:
        return False
    if posted.tzinfo is None:
        posted = posted.replace(tzinfo=timezone.utc)
    return datetime.now(timezone.utc) - posted <= timedelta(days=days)
