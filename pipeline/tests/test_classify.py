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


# --- Broadened lanes: is_relevant (docs/search-profile.md) --------------------

from gisjobs.classify import is_relevant


@pytest.mark.parametrize("title,category", [
    ("Data Analyst", Category.DATA_ANALYTICS),
    ("Senior Data Scientist", Category.DATA_ANALYTICS),
    ("Intelligence Analyst", Category.DATA_ANALYTICS),
    ("Business Intelligence Developer", Category.DATA_ANALYTICS),
    ("Engineering Manager (Data)", Category.DATA_ANALYTICS),
    ("Transportation Planner", Category.PLANNING_ENV),
    ("Senior Environmental Analyst", Category.PLANNING_ENV),
    ("Urban Planner II", Category.PLANNING_ENV),
    # Emergency management was promoted out of planning into its own lane —
    # it's a documented background (HLS degree, 10 FEMA ICS certs), not a
    # planning footnote.
    ("Emergency Management Specialist", Category.EMERGENCY_MGMT),
    ("LLM Engineer", Category.AI_SOFTWARE),
    ("AI Engineer", Category.AI_SOFTWARE),
    ("Machine Learning Engineer", Category.AI_SOFTWARE),
    ("Full Stack Engineer", Category.AI_SOFTWARE),
    ("SaaS Engineer", Category.AI_SOFTWARE),
    ("Forward Deployed Engineer", Category.AI_SOFTWARE),
])
def test_broadened_lane_titles_qualify_and_classify(title, category):
    """Max's real lanes (R3 data, planning/environment) surface and classify."""
    assert is_relevant(title, strict=True) is True
    assert classify(title) is category


def test_saas_sales_stays_excluded():
    assert is_relevant("SaaS Account Executive") is False
    assert is_relevant("AI Sales Development Representative") is False


def test_spatial_flavored_titles_stay_in_geo_categories():
    """Geo categories win over the broader lanes when both match."""
    assert classify("Spatial Data Scientist") is Category.SPATIAL_DS
    assert classify("Transportation Planner (GIS)") is Category.GIS


@pytest.mark.parametrize("title", [
    "Risk Analyst",                    # insurance lane: CLOSED after 4 rejections
    "Senior Risk Analyst",
    "Catastrophe Modeling Analyst",
    "Commercial Underwriter",
    "Financial Planner",
    "Event Planner",
])
def test_closed_lanes_are_excluded(title):
    assert is_relevant(title) is False
    assert is_relevant(title, strict=True) is False


def test_flood_risk_is_rescued_from_the_risk_exclusion():
    """'Flood Risk Analyst' is environmental work, not the closed insurance lane."""
    assert is_relevant("Flood Risk Analyst") is True
    assert classify("Flood Risk Analyst") is Category.PLANNING_ENV


def test_board_landmines_still_hold_for_is_relevant():
    """ICEYE's Chief of Staff must not pass the broadened strict gate either."""
    boilerplate = "ICEYE operates the world's largest SAR satellite constellation."
    assert is_relevant("Chief of Staff", boilerplate, strict=True) is False
    assert is_relevant("IT Site Engineer", boilerplate, strict=True) is False
    assert is_relevant("Manager, Logistics", strict=True) is False


def test_program_analyst_is_not_a_data_lane_by_itself():
    """USAJOBS 0301 'Program Analyst' must not clear the GIS hunt gate."""
    assert is_relevant("Management and Program Analyst", strict=True) is False
    assert is_relevant("Program Analyst", "Clinical operations scheduling") is False


def test_data_scientist_without_geo_flagged():
    from gisjobs.classify import data_title_lacks_geo
    assert data_title_lacks_geo("Data Scientist", "Mental health program evaluation") is True
    assert data_title_lacks_geo("Spatial Data Scientist", "") is False
    assert data_title_lacks_geo(
        "Data Analyst", "Maintain the enterprise GIS and ArcGIS Online apps"
    ) is False


def test_description_data_mentions_do_not_qualify():
    """Non-geo lanes are title-only: 'we value data analysis' isn't a data job."""
    assert is_relevant("Office Coordinator", "Strong data analysis skills a plus") is False


# --- Transferable lanes: emergency management + utilities --------------------
# GIS is everywhere; a "GIS"-only search misses the domains that hire the skill
# under other titles. These lanes are grounded in docs/search-profile.md —
# B.S. Homeland Security, 10 FEMA ICS certs, Red Cross disaster planning, and
# 8 years of operations management.

@pytest.mark.parametrize("title", [
    "Emergency Management Specialist",
    "Emergency Preparedness Coordinator",
    "Disaster Recovery Specialist",
    "Damage Assessment Analyst",
    "Hazard Mitigation Planner",
    "Continuity of Operations Analyst",
    "Homeland Security Analyst",
    "Resilience Coordinator",
])
def test_emergency_management_titles_are_relevant(title):
    assert is_relevant(title) is True
    assert classify(title) == Category.EMERGENCY_MGMT


@pytest.mark.parametrize("title", [
    "Utility GIS Analyst",
    "Outage Management Analyst",
    "Distribution Planning Engineer",
    "Vegetation Management Specialist",
    "Asset Management Analyst",
    "Fiber Network Planner",
    "Water GIS Mapping Technician",
])
def test_utility_titles_are_relevant(title):
    assert is_relevant(title) is True


@pytest.mark.parametrize("title", [
    "Business Analyst",
    "Operations Analyst",
    "Reporting Analyst",
    "Site Selection Analyst",
    "Market Analyst",
    "Power BI Developer",
])
def test_business_and_operations_titles_are_relevant(title):
    """8 years of operations management (P&L) makes these a real transfer."""
    assert is_relevant(title) is True


def test_geo_discipline_still_wins_over_domain():
    """A GIS role at a utility is GIS work, not a utilities-domain role."""
    assert classify("GIS Technician - Electric Distribution") == Category.GIS
    assert classify("GIS Analyst, Emergency Management") == Category.GIS
    assert classify("Outage Management Analyst") == Category.UTILITIES


def test_closed_insurance_lane_stays_closed():
    """search-profile.md records this lane CLOSED after 4 interview rejections.

    Broadening into utilities/business must not quietly reopen it.
    """
    for title in ("Risk Analyst", "Catastrophe Modeler",
                  "Underwriting Analyst", "Actuarial Analyst"):
        assert is_relevant(title) is False, title


def test_environmental_risk_is_still_rescued():
    """The carve-out must survive: flood/climate risk is planning, not insurance."""
    assert is_relevant("Flood Risk Analyst") is True
    assert is_relevant("Climate Risk Analyst") is True


def test_broadening_did_not_open_the_substring_traps():
    """The lanes grew; "lo-gis-tics" and "strate-gis-t" must still not match."""
    for title in ("Manager, Logistics", "Deployment Strategist",
                  "Senior Content Strategist"):
        assert is_relevant(title) is False, title


def test_unrelated_roles_still_rejected_after_broadening():
    for title in ("Registered Nurse", "Line Cook", "Warehouse Associate",
                  "Dental Hygienist"):
        assert is_relevant(title) is False, title
