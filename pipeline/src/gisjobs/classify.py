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


def _compile(terms: tuple[str, ...]) -> re.Pattern[str]:
    return re.compile("|".join(terms), re.IGNORECASE)


_CORE_RE = _compile(_CORE_TERMS)
_RS_RE = _compile(_REMOTE_SENSING_TERMS)
_CARTO_RE = _compile(_CARTOGRAPHY_TERMS)
_SURVEY_RE = _compile(_SURVEYING_TERMS)
_DS_RE = _compile(_SPATIAL_DS_TERMS)
_DEV_RE = _compile(_GEO_DEV_TERMS)
_ADJACENT_RE = _compile(_ADJACENT_TERMS)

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
_TITLE_EXCLUDE_RE = re.compile(
    r"\b(recruiter|talent acquisition|account executive|sales development|"
    r"customer success manager|office manager|executive assistant|"
    r"payroll|benefits administrator|facilities|janitor|barista|chef)\b",
    re.IGNORECASE,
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

    if _TITLE_EXCLUDE_RE.search(title):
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
    # Geo-adjacent (geology, terrain, land use) counts for *relevance* but
    # names no discipline of its own — fall through to Category.OTHER.
    return None
