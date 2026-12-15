"""Worth scoring: how worthwhile is this job for the personal NE + remote hunt?

Trust answers "is this real?". Worth answers "should I spend an application on
it this week?". Start at a neutral 40 and clamp to [0, 100]. Every adjustment
appends a :class:`~gisjobs.models.WorthReason` so the queue UI can explain itself.
"""

from __future__ import annotations

import math
import re
from datetime import datetime, timedelta, timezone

from .config import MIN_TRUST_FOR_QUEUE, NEW_ENGLAND_STATES
from .geocode import is_state_or_country_centroid
from .models import Category, Job, SourceType, WorthReason

NEUTRAL_BASE = 35

# Location fit — New England on-site must beat generic remote EO so the
# queue leads with Salem-commutable roles instead of Redlands/Helsinki.
NE_ONSITE = 24
REMOTE_ANYWHERE = 10
NE_REMOTE_HYBRID = 26  # remote + NE state listed

# Trust floor / ceiling contributions
TRUST_HIGH = 12          # trust >= 70
TRUST_OK = 6             # trust >= MIN_TRUST_FOR_QUEUE
TRUST_LOW = -25          # trust < 40

# Role fit — weights mirror the lane table in docs/search-profile.md:
# core geo strongest, planning/environment next (municipal-adjacent), data
# analytics real but third, surveying stretch, everything else negative.
CORE_GIS_CATS = {
    Category.GIS, Category.GEO_DEV, Category.SPATIAL_DS,
    Category.REMOTE_SENSING, Category.CARTOGRAPHY,
}
CORE_CATEGORY = 8
PLANNING_CATEGORY = 6
EMERGENCY_CATEGORY = 7
UTILITIES_CATEGORY = 6
AI_SOFTWARE_CATEGORY = 7  # R4 — LLM / SaaS / full-stack WITH geospatial signal
AI_SOFTWARE_SOFT = 2      # R4 without geo signal — keep, don't dominate GIS
DATA_CATEGORY = 5
SURVEYING = 4
OTHER_CAT = -8

# Municipal / public-sector employers are the DEEPEST documented lane.
MUNICIPAL = 12

# Salem-commutable tri-state beats the rest of New England.
TRI_STATE = 6
TRI_STATES = {"MA", "NH", "RI"}

# On-site and hybrid only within greater Boston (Max, 2026-11-26; recorded in
# the brain vault's bridge/profile/preferences.md). Measured from Salem, the
# home base, because that is where the drive starts: Westford (27 mi) was
# applied to, Northborough (42 mi) was "too far". A state alone is not enough
# to judge the drive, so a posting pinned only to a state centroid keeps the
# old New England bonus and says the commute is unchecked.
HOME_LAT, HOME_LNG = 42.5195, -70.8967   # Salem, MA
ONSITE_RADIUS_MILES = 30
BEYOND_COMMUTE = -30

# $65K salary floor (flexible): only a listed ceiling clearly below it hurts.
BELOW_FLOOR = -10
FLOOR_CEILING = 55_000
MEETS_FLOOR = 3
FLOOR = 65_000

# Non-US remote employers are wanted but need an eligibility check.
INTL_REMOTE_CHECK = -5

# Remote contract / one-off project gigs are explicitly wanted.
REMOTE_CONTRACT = 2
CONTRACT_TYPES = {"contract", "freelance", "temporary"}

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

# Bare data-analytics / federal analyst with no geospatial signal must not
# outrank real GIS roles just by being on-site in MA with high USAJOBS trust.
NON_GEO_DATA = -28
# Cap for postings that never clear a real lane signal (geo / planning / EM /
# utilities / surveying). Stops location+trust stacking to 100.
NO_LANE_CAP = 72

# Soften the untraceable hit when Adzuna/Indeed found a real NE GIS role but
# the employer ATS redirect 403'd — still risky, not worthless.
UNTRACEABLE_NE_GIS = -8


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
        miles = commute_miles(job)
        if miles is None:
            reasons.append(_r(
                "new_england", "On-site / hybrid in New England — commute not checked", NE_ONSITE
            ))
        elif miles <= ONSITE_RADIUS_MILES:
            reasons.append(_r(
                "new_england", f"On-site / hybrid, {miles:.0f} mi from Salem", NE_ONSITE
            ))
        else:
            reasons.append(_r(
                "beyond_commute",
                f"On-site / hybrid {miles:.0f} mi from Salem — outside greater Boston",
                BEYOND_COMMUTE,
            ))

    too_far = any(r.code == "beyond_commute" for r in reasons)
    if job.state and job.state.upper() in TRI_STATES and not too_far:
        reasons.append(_r("tri_state", "Salem-commutable tri-state (MA/NH/RI)", TRI_STATE))

    if job.remote and job.country and job.country != "US":
        reasons.append(_r(
            "intl_remote_check",
            f"Non-US employer ({job.country}) — verify US-remote eligibility",
            INTL_REMOTE_CHECK,
        ))

    # --- Trust contribution --------------------------------------------------
    if job.trust_score >= 70:
        reasons.append(_r("trust_high", f"High trust ({job.trust_score})", TRUST_HIGH))
    elif job.trust_score >= MIN_TRUST_FOR_QUEUE:
        reasons.append(_r("trust_ok", f"Acceptable trust ({job.trust_score})", TRUST_OK))
    elif job.trust_score < 40:
        reasons.append(_r("trust_low", f"Low trust ({job.trust_score})", TRUST_LOW))

    # --- Role fit ------------------------------------------------------------
    title_l = (job.title or "").lower()
    title_geo = any(k in title_l for k in TITLE_KEYWORDS)
    desc_l = (job.description or "")[:800].lower()
    ai_geo = title_geo or any(
        k in desc_l
        for k in ("gis", "geospatial", "spatial ", "arcgis", "postgis", "mapping")
    )

    if job.category in CORE_GIS_CATS:
        reasons.append(_r("core_gis", f"Core GIS category ({job.category.value})", CORE_CATEGORY))
    elif job.category == Category.PLANNING_ENV:
        reasons.append(_r("planning_lane", "Planning / environmental lane (active)", PLANNING_CATEGORY))
    elif job.category == Category.EMERGENCY_MGMT:
        reasons.append(_r("emergency_lane", "Emergency management lane (active)", EMERGENCY_CATEGORY))
    elif job.category == Category.UTILITIES:
        reasons.append(_r("utilities_lane", "Utilities / network GIS lane (active)", UTILITIES_CATEGORY))
    elif job.category == Category.AI_SOFTWARE:
        if ai_geo:
            reasons.append(_r(
                "ai_saas_lane",
                "AI / LLM / SaaS / full-stack lane with geospatial signal (R4)",
                AI_SOFTWARE_CATEGORY,
            ))
        else:
            reasons.append(_r(
                "ai_no_geo",
                "AI / SaaS lane but no geospatial signal — soft keep",
                AI_SOFTWARE_SOFT,
            ))
    elif job.category == Category.DATA_ANALYTICS:
        reasons.append(_r("data_lane", "Data analytics lane (active, R3)", DATA_CATEGORY))
    elif job.category == Category.SURVEYING:
        reasons.append(_r("surveying", "Surveying / geospatial-adjacent", SURVEYING))
    else:
        reasons.append(_r("other_category", "Non-core category", OTHER_CAT))

    if _municipal_employer(job.employer) and job.source_type != SourceType.GOV:
        reasons.append(_r(
            "municipal", "Municipal / public-sector employer (deepest lane)", MUNICIPAL
        ))

    if title_geo:
        reasons.append(_r("title_match", "Title matches GIS / geospatial keywords", TITLE_MATCH))

    lane_signal = (
        job.category in CORE_GIS_CATS
        or job.category in (
            Category.PLANNING_ENV, Category.EMERGENCY_MGMT,
            Category.UTILITIES, Category.SURVEYING,
        )
        or (job.category == Category.AI_SOFTWARE and ai_geo)
        or title_geo
    )
    if job.category == Category.DATA_ANALYTICS and not lane_signal:
        reasons.append(_r(
            "non_geo_data",
            "Data/analyst role with no geospatial signal — demoted",
            NON_GEO_DATA,
        ))

    if job.remote and (job.employment_type or "") in CONTRACT_TYPES:
        reasons.append(_r(
            "remote_contract", "Remote contract / project work (wanted)", REMOTE_CONTRACT
        ))

    # --- Freshness / pay / provenance ----------------------------------------
    if _posted_within(job.posted_date, RECENT_DAYS):
        reasons.append(_r("fresh", f"Posted within {RECENT_DAYS} days", RECENT))

    if job.salary_min is not None or job.salary_max is not None:
        reasons.append(_r("has_salary", "Salary listed", HAS_SALARY))
        if job.salary_max is not None and job.salary_max < FLOOR_CEILING:
            reasons.append(_r(
                "below_floor", f"Ceiling under the ${FLOOR:,} floor", BELOW_FLOOR
            ))
        elif job.salary_min is not None and job.salary_min >= FLOOR:
            reasons.append(_r("meets_floor", f"Starts at ≥ ${FLOOR:,}", MEETS_FLOOR))

    if job.source_type == SourceType.GOV:
        if lane_signal:
            reasons.append(_r("gov", "Government posting", GOV))
        else:
            reasons.append(_r(
                "gov_non_geo",
                "Federal posting without geospatial signal — no gov bonus",
                0,
            ))
    elif job.canonical_url and job.source_type in (SourceType.EMPLOYER, SourceType.ATS):
        reasons.append(_r("verified", "Verified employer / ATS source", VERIFIED))
    elif job.canonical_url is None:
        ne = bool(job.state and job.state.upper() in NEW_ENGLAND_STATES)
        if ne and lane_signal:
            reasons.append(_r(
                "untraceable_ne_gis",
                "No canonical URL yet, but NE + GIS signal (aggregator trace failed)",
                UNTRACEABLE_NE_GIS,
            ))
        else:
            reasons.append(_r("untraceable", "No canonical source — risky to apply", UNTRACEABLE))

    score = NEUTRAL_BASE + sum(r.weight for r in reasons)
    if not lane_signal and score > NO_LANE_CAP:
        reasons.append(_r(
            "no_lane_cap",
            f"Capped at {NO_LANE_CAP} — no GIS / planning / EM / utilities signal",
            NO_LANE_CAP - score,
        ))
        score = NO_LANE_CAP
    return max(0, min(100, score)), reasons


_MUNICIPAL_EMPLOYER_RE = re.compile(
    r"\b(town of|city of|county|commonwealth of|state of|regional planning|"
    r"planning commission|council of governments|metropolitan planning|"
    r"transit authority|water authority|public schools)\b",
    re.IGNORECASE,
)


def commute_miles(job: Job) -> float | None:
    """Straight-line miles from Salem to the job's pin, or None when unknown.

    None covers both a missing pin and a pin that is only a state or country
    centroid: Massachusetts' centroid sits near Worcester, so trusting it would
    mark every "Massachusetts" posting as too far.
    """
    if job.lat is None or job.lng is None:
        return None
    if is_state_or_country_centroid(job.lat, job.lng):
        return None
    lat1, lat2 = math.radians(HOME_LAT), math.radians(job.lat)
    dlat = lat2 - lat1
    dlng = math.radians(job.lng - HOME_LNG)
    a = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlng / 2) ** 2
    return 3958.8 * 2 * math.asin(math.sqrt(a))


def _municipal_employer(employer: str) -> bool:
    return bool(employer and _MUNICIPAL_EMPLOYER_RE.search(employer))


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
