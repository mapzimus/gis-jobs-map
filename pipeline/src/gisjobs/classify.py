"""Classify a posting: is it geospatial, and which :class:`Category` is it?

Two pure-logic functions, no network (TDD'd in tests/test_classify.py):

* :func:`is_geospatial` — the relevance gate for key-free ATS discovery. An
  employer's public job board carries *every* open role, so we keep only the
  geospatial ones.
* :func:`classify` — maps a posting to a :class:`Category`, which drives the
  web app's category filter and the ``core_gis`` bonus in :mod:`worth`.

**Word boundaries matter.** The literal substring ``gis`` appears inside
"lo*gis*tics", "strate*gis*t", and "lo*gis*tician" — matching it naively pulls
supply-chain and marketing roles into a GIS job hunt. Every short keyword here
is matched with ``\\b`` boundaries for exactly that reason.
"""

from __future__ import annotations

import re

from .models import Category

# --- Keyword vocabulary -------------------------------------------------------
# Each entry is a regex fragment matched case-insensitively against
# "title + description". Multi-word phrases are unambiguous on their own;
# short tokens (gis, sar, gps) are wrapped in \b to avoid substring traps.

_CORE_TERMS: tuple[str, ...] = (
    r"\bgis\b", r"\bgi\.?s\.?\b", r"arcgis", r"\bqgis\b", r"postgis",
    r"geospatial", r"geographic information", r"\besri\b",
    r"geomatics?", r"geoinformat",
)

_REMOTE_SENSING_TERMS: tuple[str, ...] = (
    r"remote sensing", r"\blidar\b", r"\bsar\b", r"synthetic aperture",
    r"earth observation", r"hyperspectral", r"multispectral",
    r"satellite imagery", r"imagery analy", r"photogrammetr",
    r"orthorectif", r"\bndvi\b", r"\bradiometr",
    # "Raster & Imagery" is a real Esri engineering team. Bare \bimagery\b is
    # deliberately NOT here — it would catch marketing's "brand imagery".
    r"\braster\b", r"georeferenc", r"orthoimag",
)

_CARTOGRAPHY_TERMS: tuple[str, ...] = (
    r"cartograph", r"\bmapmak", r"map production", r"map design",
    r"basemap", r"\batlas\b",
)

_SURVEYING_TERMS: tuple[str, ...] = (
    r"land survey", r"survey technician", r"survey crew", r"survey party",
    r"party chief", r"geodes", r"geodetic", r"\bgnss\b",
    r"\bsurveyor\b", r"total station",
)

_SPATIAL_DS_TERMS: tuple[str, ...] = (
    r"spatial data scien", r"geospatial data scien", r"spatial analytics",
    r"geostatistic", r"spatial statistic", r"spatial model",
    r"geospatial scien", r"spatial machine learning",
)

_GEO_DEV_TERMS: tuple[str, ...] = (
    r"geospatial engineer", r"geospatial software", r"geospatial developer",
    r"gis developer", r"gis engineer", r"mapping engineer",
    r"mapping platform", r"maps? platform", r"geospatial platform",
    r"location intelligence", r"\bmaplibre\b", r"\bmapbox\b",
    r"spatial database", r"geo(?:-|\s)?data engineer",
    # Navigation/routing/geocoding are geospatial engineering, not logistics:
    # Mapbox's "Navigation SDK" and "Routing Cost" roles are squarely the
    # work this hunt is for.
    r"navigation sdk", r"\bnavigation\b.*\b(sdk|engine|platform|team)\b",
    r"\brouting\b", r"\bgeocoding\b", r"\bgeofenc", r"turn.by.turn",
    r"\bhd maps?\b", r"map matching", r"\bisochrone",
)

# Broader "geo-adjacent" vocabulary — enough to be relevant, not enough to
# pin down a category on its own.
_ADJACENT_TERMS: tuple[str, ...] = (
    r"\bgeology\b", r"\bgeologist\b", r"hydrogeolog", r"geoscien",
    r"\bgeographer\b", r"geography", r"topograph", r"terrain analy",
    r"spatial analy", r"geoprocessing", r"\bgeodatabase\b",
    r"aerial imagery", r"drone mapping", r"\buav\b.*(?:mapping|survey)",
    r"digital elevation", r"\bdem\b|\bdsm\b|\bdtm\b",
    r"land cover", r"land use planning", r"precision agricultur",
)

# --- Non-geo lanes from the real search (docs/search-profile.md) --------------
# Max's documented active lanes beyond GIS: R3 data-analyst/scientist work and
# planning/environmental/transportation roles. These qualify a posting on
# their own; worth.py ranks them below core geo categories.

_DATA_TERMS: tuple[str, ...] = (
    r"data analyst", r"data scientist", r"data science", r"data engineer",
    r"analytics engineer", r"business intelligence", r"\bbi analyst\b",
    r"\bbi developer\b", r"data manager", r"data visualization",
    r"machine learning", r"statistician",
    r"research analyst", r"reporting analyst",
    # Title shapes like "Engineering Manager (Data)" / "Head of Data" that
    # name the data function without the word-pair (real Overstory titles).
    r"\(data\)", r"head of data\b", r"data lead\b", r"data team\b",
    # B.S. Homeland Security (Intelligence Analysis) — uncleared analyst roles.
    r"intelligence analyst", r"crime analyst",
    # Business/operations analytics. 8 years of hotel operations management
    # (P&L, teams, stakeholders) plus a stats-teaching present make these a
    # real transfer, not a stretch.
    r"business analyst", r"business systems analyst", r"operations analyst",
    r"operations research", r"performance analyst",
    r"reporting (?:analyst|specialist)", r"insights analyst",
    r"decision (?:support|scien)", r"quantitative analyst",
    r"analytics (?:manager|lead|specialist)", r"\bsql developer\b",
    r"dashboard (?:developer|analyst)", r"\btableau\b", r"power ?bi",
    # Site selection / market geography — business questions answered with maps.
    r"market (?:analyst|research analyst)", r"site selection",
    r"location analytics", r"territory (?:plann|analyst)",
    # NOTE: bare "program analyst" is intentionally omitted — USAJOBS series
    # 0301 floods with VHA/admin Program Analyst roles that match the data
    # lane regex but have zero geospatial content (worth-100 false positives).
    # NOTE: "ml engineer" / LLM titles live in _AI_TERMS (ai_software lane).
)

# AI / LLM / SaaS / full-stack engineering (docs/search-profile.md R4).
# Title-shaped on purpose — "AI" in a marketing blurb must not qualify a
# random role. Sales/CS SaaS titles stay in _TITLE_EXCLUDE_RE.
_AI_TERMS: tuple[str, ...] = (
    r"\bllm\b", r"large language model", r"\bllms\b",
    r"generative ai", r"\bgenai\b", r"\bgen.?ai\b",
    r"\bai engineer\b", r"ai software engineer", r"applied ai",
    r"ai application", r"ai platform engineer", r"ai developer",
    r"machine learning engineer", r"\bml engineer\b", r"\bmlops\b",
    r"\bllmops\b", r"prompt engineer", r"retrieval.augmented",
    r"\brag\b (?:engineer|developer|specialist)",
    r"foundation model", r"ai research engineer",
    r"forward deployed engineer", r"\bfde\b",
    r"full.?stack (?:engineer|developer)",
    r"fullstack (?:engineer|developer)",
    r"saas (?:engineer|developer|architect)",
    r"software engineer.*\b(ai|llm|ml|genai|saas)\b",
    r"\b(ai|llm|ml|genai)\b.*software engineer",
    r"ai.?assisted", r"llm.?powered", r"agentic (?:ai|engineer|workflow)",
    r"langchain", r"llamaindex", r"openai", r"anthropic",
    r"nlp engineer", r"natural language (?:processing|engineer)",
)

_PLANNING_TERMS: tuple[str, ...] = (
    r"urban plann", r"city plann", r"regional plann", r"town plann",
    r"transportation plann", r"transit plann", r"environmental plann",
    r"land use plann", r"community development", r"comprehensive plann",
    r"\bzoning\b", r"\bmpo\b", r"long.range plann",
    r"environmental analyst", r"environmental scientist",
    r"environmental specialist", r"sustainability analyst",
    r"conservation (?:analyst|specialist|scientist|technician)",
    r"transportation analyst", r"transit analyst",
    r"climate (?:analyst|resilien|risk)", r"floodplain", r"flood risk",
    r"coastal resilien",
)

# Emergency management — its own lane, not a planning footnote. B.S. Homeland
# Security (Intelligence Analysis), 10 FEMA ICS certs, Red Cross disaster
# planning. GIS is the working tool of an EOC: damage assessment, hazard
# mapping, resource staging, situational awareness.
_EMERGENCY_TERMS: tuple[str, ...] = (
    r"emergency management", r"emergency preparedness", r"emergency plann",
    r"emergency services", r"emergency operations",
    r"disaster (?:recovery|response|preparedness|services|management)",
    r"damage assessment", r"hazard mitigation", r"mitigation plann",
    r"continuity of operations", r"\bcoop\b(?!erat)", r"business continuity",
    r"incident management", r"incident command", r"\beoc\b",
    r"public safety (?:analyst|gis|data|technolog)", r"\bng9.?1.?1\b",
    r"homeland security", r"resilience (?:coordinator|manager|plann|analyst)",
    r"\bfema\b", r"disaster recovery specialist", r"crisis management",
)

# Utilities — electric, gas, water, sewer, stormwater, telecom. These run on
# spatial network data; the titles rarely say "GIS" but the work is it.
_UTILITY_TERMS: tuple[str, ...] = (
    r"utility (?:gis|analyst|network|data|asset|mapping|technician|engineer)",
    r"utilities (?:gis|analyst|network|data|asset|mapping)",
    r"outage management", r"\boms\b(?!\w)", r"distribution (?:plann|design|analyst)",
    r"(?:electric|gas|water|sewer|stormwater|wastewater) (?:gis|mapping|network|asset)",
    r"asset management (?:analyst|specialist|coordinator|system)",
    r"\bgis\b.*\butilit", r"\butilit.*\bgis\b",
    r"vegetation management", r"joint use", r"pole attachment",
    r"(?:fiber|telecom|broadband) (?:network|route|plann|design|engineer)",
    r"outside plant", r"\bosp engineer", r"network plann",
    r"locat(?:e|ing) technician", r"one.call", r"\b811\b",
    r"\bami\b analytics", r"meter data",
)


def _compile(terms: tuple[str, ...]) -> re.Pattern[str]:
    return re.compile("|".join(terms), re.IGNORECASE)


_CORE_RE = _compile(_CORE_TERMS)
_RS_RE = _compile(_REMOTE_SENSING_TERMS)
_CARTO_RE = _compile(_CARTOGRAPHY_TERMS)
_SURVEY_RE = _compile(_SURVEYING_TERMS)
_DS_RE = _compile(_SPATIAL_DS_TERMS)
_DEV_RE = _compile(_GEO_DEV_TERMS)
_ADJACENT_RE = _compile(_ADJACENT_TERMS)
_DATA_RE = _compile(_DATA_TERMS)
_PLAN_RE = _compile(_PLANNING_TERMS)
_EMERGENCY_RE = _compile(_EMERGENCY_TERMS)
_UTILITY_RE = _compile(_UTILITY_TERMS)
_AI_RE = _compile(_AI_TERMS)

# Any of these in the TITLE makes a posting relevant on its own.
_STRONG_RE = _compile(
    _CORE_TERMS
    + _REMOTE_SENSING_TERMS
    + _CARTOGRAPHY_TERMS
    + _SURVEYING_TERMS
    + _SPATIAL_DS_TERMS
    + _GEO_DEV_TERMS
)

# Roles that keep showing up on geospatial employers' boards but are not the
# job we're hunting — recruiters, sales, and facilities staff AT a GIS company.
# Plus Max's CLOSED lanes (docs/search-profile.md): insurance/risk analyst had
# four full-interview rejections, so those titles are excluded outright, and
# "planner" without a planning qualifier is usually events/finance.
_TITLE_EXCLUDE_RE = re.compile(
    r"\b(recruiter|talent acquisition|account executive|sales development|"
    r"customer success(?:\s+manager)?|manager[,\s]+customer success|"
    r"office manager|executive assistant|"
    r"payroll|benefits administrator|facilities|janitor|barista|chef|"
    r"risk analyst|catastrophe|underwrit|actuari|claims adjust|"
    r"financial plann|event plann|meeting plann|wedding plann|"
    r"network plann|ads?\s+ml|ads?\s+engagement|"
    r"saas (?:sales|ae|sdr|bdr|account)|ai (?:sales|account executive))\b",
    re.IGNORECASE,
)

# Environmental risk work is NOT the closed insurance lane: a "Flood Risk
# Analyst" at an engineering consultancy is a planning/environmental role.
_EXCLUDE_RESCUE_RE = re.compile(
    r"\b(flood|climate|hazard|coastal|environmental|natural)\b", re.IGNORECASE
)


def _excluded(title: str) -> bool:
    """Title-level exclusion, with the environmental-risk carve-out."""
    return bool(
        _TITLE_EXCLUDE_RE.search(title) and not _EXCLUDE_RESCUE_RE.search(title)
    )


def is_geospatial(title: str, description: str = "", *, strict: bool = False) -> bool:
    """True if this posting is a geospatial / GIS-adjacent role.

    A strong term in the **title** always qualifies. What happens when the
    title is silent depends on where the posting came from:

    ``strict=False`` (default, for search-engine discovery) also accepts two
    distinct strong signals in the description, because search results carry
    truncated or SEO-mangled titles.

    ``strict=True`` (for ATS board enumeration) requires the title to carry
    the signal. On a company's own board the title is clean and
    authoritative, and the description is *not* evidence: every posting at a
    satellite company repeats the same boilerplate ("operates the world's
    largest SAR constellation"), which is enough to clear any description
    threshold. Without this, enumerating ICEYE's board returns its Chief of
    Staff and IT Site Engineer as geospatial roles.
    """
    title = title or ""
    description = description or ""

    if _excluded(title):
        return False
    if _STRONG_RE.search(title):
        return True
    if strict:
        return False

    # A geo-adjacent title (geologist, terrain analyst) counts once the
    # description confirms the role is actually spatial.
    if _ADJACENT_RE.search(title) and (
        _STRONG_RE.search(description) or _ADJACENT_RE.search(description)
    ):
        return True

    # Otherwise fall back to the description alone, but demand corroboration:
    # one incidental "ArcGIS a plus" should not qualify an unrelated role.
    hits = {m.group(0).lower() for m in _STRONG_RE.finditer(description)}
    return len(hits) >= 2


def is_relevant(title: str, description: str = "", *, strict: bool = False) -> bool:
    """True if this posting belongs to ANY of Max's active lanes.

    Superset of :func:`is_geospatial`: also accepts data-analytics and
    planning/environmental titles (docs/search-profile.md). The ``strict``
    flag keeps the same meaning — on an ATS board the TITLE must carry the
    signal, so ICEYE's Chief of Staff still fails while Overstory's
    "Engineering Manager (Data)" passes. Non-geo lanes are title-only in both
    modes: a description mentioning "data analysis" must not qualify an
    unrelated role.
    """
    title = title or ""
    if _excluded(title):
        return False
    if (
        _PLAN_RE.search(title)
        or _DATA_RE.search(title)
        or _EMERGENCY_RE.search(title)
        or _UTILITY_RE.search(title)
        or _AI_RE.search(title)
    ):
        return True
    return is_geospatial(title, description, strict=strict)


def data_title_lacks_geo(title: str, description: str = "") -> bool:
    """True for a bare data-lane title with no geospatial corroboration.

    Used to keep federal / aggregator "Data Scientist" clinical-admin noise
    out of USAJOBS and to demote them in worth scoring. A "Spatial Data
    Scientist" or a data role whose description cites GIS/ArcGIS still passes.
    AI / LLM / SaaS engineering titles are their own lane — not demoted here.
    """
    title = title or ""
    description = description or ""
    if not _DATA_RE.search(title):
        return False
    if _AI_RE.search(title):
        return False
    if _STRONG_RE.search(title) or _PLAN_RE.search(title) or _EMERGENCY_RE.search(title):
        return False
    if _UTILITY_RE.search(title):
        return False
    blob = f"{title}\n{description}"
    if _STRONG_RE.search(blob) or re.search(
        r"\b(gis|geospatial|arcgis|qgis|postgis|geodatabase|cartograph|"
        r"remote sensing|lidar|spatial analys)\b",
        blob,
        re.IGNORECASE,
    ):
        return False
    return True


def classify(title: str, description: str = "") -> Category:
    """Map a posting to its :class:`Category`.

    The title is weighted over the description: a "GIS Analyst" whose
    description happens to mention LiDAR is still :attr:`Category.GIS`. Only
    when the title is uninformative do we consult the description.
    """
    title = title or ""
    description = description or ""

    for text in (title, f"{title}\n{description}"):
        category = _classify_text(text)
        if category is not None:
            return category
    return Category.OTHER


def _classify_text(text: str) -> Category | None:
    """Most-specific-first classification of one text blob."""
    if not text.strip():
        return None
    # Specific disciplines first — they'd otherwise be swallowed by the
    # generic GIS bucket (a "LiDAR Analyst" is remote sensing, not plain GIS).
    if _SURVEY_RE.search(text):
        return Category.SURVEYING
    if _RS_RE.search(text):
        return Category.REMOTE_SENSING
    if _CARTO_RE.search(text):
        return Category.CARTOGRAPHY
    if _DS_RE.search(text):
        return Category.SPATIAL_DS
    if _DEV_RE.search(text):
        return Category.GEO_DEV
    if _CORE_RE.search(text):
        return Category.GIS
    # Non-geo lanes come AFTER every geo category so "Spatial Data Scientist"
    # stays spatial_ds and "Transportation Planner (GIS)" stays gis. Likewise
    # a "GIS Technician - Electric Distribution" is gis, while an "Outage
    # Management Analyst" is utilities.
    if _EMERGENCY_RE.search(text):
        return Category.EMERGENCY_MGMT
    if _UTILITY_RE.search(text):
        return Category.UTILITIES
    if _AI_RE.search(text):
        return Category.AI_SOFTWARE
    if _PLAN_RE.search(text):
        return Category.PLANNING_ENV
    if _DATA_RE.search(text):
        return Category.DATA_ANALYTICS
    # Geo-adjacent (geology, terrain, land use) counts for *relevance* but
    # names no discipline of its own — fall through to Category.OTHER.
    return None
