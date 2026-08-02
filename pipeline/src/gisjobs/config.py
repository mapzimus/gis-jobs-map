"""Configuration + the SOURCE REGISTRY.

Central place to declare WHERE we look and HOW we recognize canonical sources.
Keep secrets in the environment (.env) — never here. See PLAN.md.
"""

from __future__ import annotations

import os

# --- Secrets (loaded from .env via python-dotenv in pipeline.main) -----------
FIRECRAWL_API_KEY = os.getenv("FIRECRAWL_API_KEY", "")
USAJOBS_API_KEY = os.getenv("USAJOBS_API_KEY", "")
USAJOBS_EMAIL = os.getenv("USAJOBS_EMAIL", "")
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")

# --- Personal search scope: New England on-site + remote anywhere ------------
NEW_ENGLAND_STATES: frozenset[str] = frozenset({"CT", "MA", "ME", "NH", "RI", "VT"})

NEW_ENGLAND_CITIES: list[str] = [
    "Boston", "Cambridge", "Worcester", "Springfield",
    "Providence", "Hartford", "New Haven", "Portland ME",
    "Burlington VT", "Manchester NH", "Concord NH", "Augusta ME",
]

# Discovery queries: GIS + GIS-adjacent, biased toward New England and remote.
SEARCH_QUERIES: list[str] = [
    # Core GIS
    "GIS Analyst New England",
    "GIS Specialist Massachusetts",
    "GIS Technician Boston",
    "GIS Coordinator Connecticut",
    "GIS Analyst remote",
    # Geospatial engineering / data
    "Geospatial Developer remote",
    "Geospatial Data Engineer remote",
    "Spatial Data Scientist remote",
    "GIS Developer Massachusetts",
    # Remote sensing / cartography / survey
    "Remote Sensing Scientist remote",
    "Cartographer New England",
    "Land Surveyor Massachusetts",
    "Photogrammetrist remote",
    "LiDAR Analyst remote",
    # Adjacent: planning, environmental, utilities
    "Geospatial Analyst remote",
    "GIS Planner New England",
    "Environmental GIS Analyst Massachusetts",
    "Utilities GIS Analyst New England",
]

# International remote — Firecrawl searches without a US country bias.
REMOTE_INTL_QUERIES: list[str] = [
    "remote GIS Analyst",
    "remote Geospatial Engineer",
    "work from home GIS Specialist",
    "remote Cartographer",
    "remote Spatial Data Scientist",
    "remote Sensing Analyst remote job",
]

# --- USAJOBS occupational series for geospatial roles ------------------------
# 0150 Geography, 1370 Cartography, 1372 Geodesy/Geophysics, 1373 Land Surveying
USAJOBS_SERIES: list[str] = ["0150", "1370", "1372", "1373"]

# USAJOBS location names that map to New England (plus nationwide telework).
USAJOBS_LOCATIONS: list[str] = [
    "Massachusetts", "Connecticut", "Maine", "New Hampshire",
    "Rhode Island", "Vermont", "Boston, Massachusetts",
]

# --- ATS canonical-source detection ------------------------------------------
ATS_PATTERNS: dict[str, str] = {
    "boards.greenhouse.io": "greenhouse",
    "job-boards.greenhouse.io": "greenhouse",
    "jobs.lever.co": "lever",
    "jobs.ashbyhq.com": "ashby",
    "myworkdayjobs.com": "workday",
    "icims.com": "icims",
    "smartrecruiters.com": "smartrecruiters",
}

ATS_API_TEMPLATES: dict[str, str] = {
    "greenhouse": "https://boards-api.greenhouse.io/v1/boards/{slug}/jobs?content=true",
    "lever": "https://api.lever.co/v0/postings/{slug}?mode=json",
    "ashby": "https://api.ashbyhq.com/posting-api/job-board/{slug}?includeCompensation=true",
}

# --- ATS BOARD REGISTRY (key-free discovery) ---------------------------------
# Geospatial employers whose public job boards we enumerate directly. These are
# unauthenticated JSON APIs, so this is the ONE discovery surface that works
# with no secrets configured — a bare checkout and CI both get real jobs.
#
# Every slug below was verified live against its vendor API. A dead slug is
# harmless (fetch_board logs and returns nothing), but keep the list honest:
# only add employers that actually post geospatial roles, since each entry
# costs one HTTP round trip per refresh.
#
# (vendor, board slug, employer display name)
ATS_BOARDS: list[tuple[str, str, str]] = [
    # --- Core GIS / mapping ---------------------------------------------
    ("greenhouse", "esri", "Esri"),
    ("ashby", "mapbox", "Mapbox"),
    ("greenhouse", "woolpert", "Woolpert"),  # surveying / lidar / GIS analysis
    # --- Earth observation / remote sensing ------------------------------
    ("greenhouse", "planetlabs", "Planet Labs"),
    ("ashby", "iceye", "ICEYE"),
    ("greenhouse", "blacksky", "BlackSky"),
    ("greenhouse", "spire", "Spire Global"),
    ("greenhouse", "muonspace", "Muon Space"),
    ("greenhouse", "albedo", "Albedo"),
    ("greenhouse", "hawkeye360", "HawkEye 360"),
    ("greenhouse", "nearspacelabs", "Near Space Labs"),
    ("greenhouse", "slingshotaerospace", "Slingshot Aerospace"),
    # --- Geospatial analytics / applied ----------------------------------
    ("greenhouse", "zestyai", "ZestyAI"),
    ("greenhouse", "koboldmetals", "KoBold Metals"),
    ("greenhouse", "vannevarlabs", "Vannevar Labs"),
    ("ashby", "sylvera", "Sylvera"),
    ("ashby", "skydio", "Skydio"),
    ("ashby", "pointone", "Point One Navigation"),
    ("lever", "gridware", "Gridware"),
]

AGGREGATOR_HOSTS: set[str] = {
    "indeed.com", "linkedin.com", "ziprecruiter.com", "glassdoor.com",
    "simplyhired.com", "monster.com", "careerbuilder.com", "adzuna.com",
    "jooble.org", "talent.com", "jobrapido.com", "lensa.com",
}

GIS_BOARD_HOSTS: set[str] = {
    "gisjobs.com", "gjc.org", "geosearch.com", "earthworks-jobs.com",
}

FREE_EMAIL_DOMAINS: set[str] = {
    "gmail.com", "yahoo.com", "outlook.com", "hotmail.com", "aol.com", "proton.me",
}

# --- Apply sprint defaults ---------------------------------------------------
SPRINT_DAYS = 7
DEFAULT_APPS_PER_DAY = 5
MIN_TRUST_FOR_QUEUE = 55
MIN_WORTH_FOR_QUEUE = 50

# Output locations (the contract the web app reads). Relative to pipeline/.
JOBS_JSON = "../web/public/data/jobs.json"
META_JSON = "../web/public/data/meta.json"
QUEUE_JSON = "../web/public/data/queue.json"
APPLICATIONS_JSON = "data/applications.json"
