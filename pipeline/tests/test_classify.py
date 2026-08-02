"""Tests for classify.py — relevance gating and category assignment.

The substring-trap cases are not hypothetical: probing real Greenhouse/Lever/
Ashby boards, a naive ``"gis" in title.lower()`` filter matched "Manager,
Logistics", "Deployment Strategist", and "Marketing Media Strategist" — every
one a false positive from the letters inside *lo-gis-tics* / *strate-gis-t*.
"""

from __future__ import annotations

import pytest

from gisjobs.classify import classify, is_geospatial
from gisjobs.models import Category


# --- Relevance gate: the substring traps ------------------------------------

@pytest.mark.parametrize("title", [
    "Manager, Logistics",
    "Deployment Strategist",
    "Marketing Media Strategist, International (Contract)",
    "Logistics and Tool Control Manager",
    "Senior Content Strategist",
    "Materials Planning & Logistics Lead",
])
def test_substring_traps_are_not_geospatial(title):
    """'gis' inside logistics/strategist must never qualify a posting."""
    assert is_geospatial(title) is False


@pytest.mark.parametrize("title", [
    "GIS Analyst",
    "GIS Specialist II",
    "Senior Applied Scientist, Geospatial",
    "Senior Remote Sensing Data Scientist",
    "Cartographer",
    "LiDAR Technician",
    "Land Surveyor",
    "C++ Software Developer II - Raster & Imagery",
    "Geospatial Data Engineer",
    "Design Researcher, Geospatial & Utility Operations",
])
def test_real_geospatial_titles_qualify(title):
    assert is_geospatial(title) is True


def test_unrelated_role_is_not_geospatial():
    assert is_geospatial("Senior Backend Engineer", "We use Python and Go.") is False


def test_marketing_imagery_is_not_geospatial():
    """'raster' qualifies a posting; bare 'imagery' must not."""
    assert is_geospatial("Brand Imagery Designer") is False
    assert is_geospatial("Raster Data Engineer") is True


def test_recruiting_role_at_a_gis_company_is_excluded():
    """Esri's board carries recruiters too — title exclusions win over terms."""
    assert is_geospatial("Recruiter - GIS Products", "Hiring for our GIS team") is False
    assert is_geospatial("Account Executive, ArcGIS") is False


def test_description_needs_corroboration():
    """One incidental mention is not enough; two distinct signals are."""
    weak = "Nice to have: ArcGIS experience."
    assert is_geospatial("Business Analyst", weak) is False

    strong = "You will build geospatial pipelines and maintain our PostGIS database."
    assert is_geospatial("Data Engineer", strong) is True


def test_strict_mode_ignores_company_boilerplate():
    """The bug strict mode exists to fix.

    Every posting at a SAR-satellite company repeats the same marketing
    paragraph. Judged on description, the Chief of Staff role looks as
    geospatial as the remote sensing scientist next to it.
    """
    boilerplate = (
        "ICEYE operates the world's largest SAR satellite constellation, "
        "delivering satellite imagery and earth observation data to customers."
    )
    assert is_geospatial("Chief of Staff, UAE", boilerplate) is True    # lenient
    assert is_geospatial("Chief of Staff, UAE", boilerplate, strict=True) is False
    assert is_geospatial("IT Site Engineer - Japan", boilerplate, strict=True) is False


def test_strict_mode_still_keeps_real_geospatial_titles():
    boilerplate = "We build satellites and imagery products."
    for title in (
        "Senior Remote Sensing Data Scientist",
        "Senior Applied Scientist, Geospatial",
        "Lidar Technician",
        "GIS Analyst",
    ):
        assert is_geospatial(title, boilerplate, strict=True) is True, title


def test_adjacent_title_qualifies_with_supporting_description():
    assert is_geospatial(
        "Exploration Geologist",
        "Terrain analysis and spatial analysis of survey data.",
    ) is True


def test_empty_input_is_not_geospatial():
    assert is_geospatial("") is False
    assert is_geospatial("", "") is False


# --- Category assignment ------------------------------------------------------

@pytest.mark.parametrize("title,expected", [
    ("GIS Analyst", Category.GIS),
    ("GIS Specialist", Category.GIS),
    ("ArcGIS Enterprise Administrator", Category.GIS),
    ("Remote Sensing Scientist", Category.REMOTE_SENSING),
    ("LiDAR Analyst", Category.REMOTE_SENSING),
    ("Earth Observation Data Analyst", Category.REMOTE_SENSING),
    ("Cartographer", Category.CARTOGRAPHY),
    ("Senior Map Designer", Category.CARTOGRAPHY),
    ("Land Surveyor", Category.SURVEYING),
    ("Survey Technician", Category.SURVEYING),
    ("Geodesy Engineer", Category.SURVEYING),
    ("Spatial Data Scientist", Category.SPATIAL_DS),
    ("Geospatial Data Scientist", Category.SPATIAL_DS),
    ("Geospatial Software Engineer", Category.GEO_DEV),
    ("GIS Developer", Category.GEO_DEV),
    ("Senior Backend Engineer", Category.OTHER),
])
def test_classify_by_title(title, expected):
    assert classify(title) == expected


def test_specific_discipline_beats_generic_gis():
    """A LiDAR role that also says GIS is remote sensing, not plain GIS."""
    assert classify("LiDAR Analyst", "Works with GIS data daily") == Category.REMOTE_SENSING


def test_title_outweighs_description():
    assert classify("GIS Analyst", "Some LiDAR and cartography exposure") == Category.GIS


def test_description_used_when_title_is_uninformative():
    assert classify("Analyst II", "Maintain ArcGIS layers and geodatabases") == Category.GIS
    assert classify("Consultant", "Nothing spatial here") == Category.OTHER


def test_classify_handles_empty_input():
    assert classify("") == Category.OTHER
    assert classify("", "") == Category.OTHER


def test_logistics_title_is_not_gis_category():
    assert classify("Manager, Logistics") == Category.OTHER
