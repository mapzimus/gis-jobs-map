"""Configuration + the SOURCE REGISTRY.

Central place to declare WHERE we look and HOW we recognize canonical sources.
Keep secrets in the environment (.env) — never here. See PLAN.md.
"""

from __future__ import annotations

import os

from dotenv import load_dotenv

# .env must load BEFORE the getenv calls below, and this module is imported
# long before pipeline.main() runs — so the load happens here, at import
# time. (Latent bug: main() used to load it, by which point these constants
# had already been frozen as "" — keys in .env were silently ignored.)
# find_dotenv walks up from this file, so pipeline/.env is found regardless
# of the caller's working directory; real env vars (CI secrets) still win.
load_dotenv()

# --- Secrets ------------------------------------------------------------------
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
# Ordered by value — Firecrawl only runs the first FIRECRAWL_MAX_QUERIES, so
# Boston/NE adjacent lanes (data, planning, municipal) are interleaved UP FRONT
# with core GIS. Putting them after remote EO queries meant the free-plan rate
# limit killed the sweep before Max's deepest lanes ever ran.
SEARCH_QUERIES: list[str] = [
    # --- First budget window: Salem-commutable adjacent + core GIS ----------
    "GIS Analyst Massachusetts",
    "GIS Specialist Boston",
    "Data Analyst Boston Massachusetts",
    "Transportation Planner Boston",
    "Urban Planner Massachusetts",
    "Environmental Analyst Massachusetts",
    "municipal GIS Massachusetts",
    "Community Development Analyst Boston",
    "GIS Coordinator New England",
    "Intelligence Analyst Massachusetts",
    "Emergency Management Specialist Massachusetts",
    "Business Intelligence Analyst Boston",
    "Data Scientist Massachusetts",
    "GIS Technician Massachusetts",
    "Regional Planner Massachusetts",
    "Cartographer New England",
    # --- Spillover (runs when Firecrawl budget / rate limit allows) ---------
    "GIS Analyst remote",
    "Geospatial Analyst remote",
    "Geospatial Developer remote",
    "Geospatial Data Engineer remote",
    "Spatial Data Scientist remote",
    "GIS Developer Massachusetts",
    "Remote Sensing Analyst remote",
    "LiDAR Analyst remote",
    "Photogrammetrist remote",
    "GIS contract remote",
    "freelance GIS specialist remote",
    "municipal GIS consultant Massachusetts",
]

# International remote — Firecrawl searches without a US country bias.
REMOTE_INTL_QUERIES: list[str] = [
    "remote GIS Analyst",
    "remote Geospatial Engineer",
    "remote GIS Specialist",
    "remote Cartographer",
    "remote Spatial Data Scientist",
    "remote Sensing Analyst",
    "remote Data Analyst geospatial",
    "work from home GIS",
]

# --- USAJOBS occupational series for geospatial + adjacent-lane roles --------
# 0150 Geography, 1370 Cartography, 1371 Cartographic Technician,
# 1372 Geodesy/Geophysics, 1373 Land Surveying, plus the broadened lanes:
# 0020 Community Planning, 1560 Data Science (docs/search-profile.md).
USAJOBS_SERIES: list[str] = ["0150", "1370", "1371", "1372", "1373", "0020", "1560"]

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
    "bamboohr.com": "bamboo",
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
    ("ashby", "radiant", "Radiant Earth"),
    ("greenhouse", "developmentseed", "Development Seed"),
    ("ashby", "element84", "Element 84"),
    # --- Geospatial analytics / applied ----------------------------------
    ("greenhouse", "zestyai", "ZestyAI"),
    ("greenhouse", "koboldmetals", "KoBold Metals"),
    ("greenhouse", "vannevarlabs", "Vannevar Labs"),
    ("ashby", "sylvera", "Sylvera"),
    ("ashby", "skydio", "Skydio"),
    ("ashby", "pointone", "Point One Navigation"),
    ("lever", "gridware", "Gridware"),
    # --- Added 2026-08-02 (each slug verified live; docs/search-profile.md) --
    ("ashby", "foursquare", "Foursquare"),
    ("greenhouse", "overstory", "Overstory"),        # satellite vegetation intel, EU remote-first
    # Employers from Max's real application history.
    ("ashby", "opengov", "OpenGov"),
    ("ashby", "civilgrid", "CivilGrid"),
    # New England: BSC Group (warm referral — remote sensing) via BambooHR.
    ("bamboo", "bsccompanies", "BSC Group"),
    # Workday tenants use slug format "tenant:wdhost:site".
    ("workday", "mitre:wd5:MITRE", "MITRE"),
]

# --- Remote job board feeds (key-free) ----------------------------------------
# gate: "relevant" = feed already query-filtered, apply the broad lane gate;
#       "geo"      = firehose / broad-tag feed, demand a geospatial signal.
# Broad Jobicy tags (data/analyst/python) MUST stay on gate=geo — otherwise the
# corpus floods with Meta/Reddit "Data Scientist" roles and crowds out the
# Boston planning / municipal / GIS-adjacent hunt (docs/search-profile.md).
REMOTE_BOARD_SOURCES: list[dict] = [
    {"provider": "remotive", "gate": "relevant",
     "url": "https://remotive.com/api/remote-jobs?search=gis"},
    {"provider": "remotive", "gate": "relevant",
     "url": "https://remotive.com/api/remote-jobs?search=geospatial"},
    {"provider": "remotive", "gate": "relevant",
     "url": "https://remotive.com/api/remote-jobs?search=cartograph"},
    {"provider": "remotive", "gate": "relevant",
     "url": "https://remotive.com/api/remote-jobs?search=arcgis"},
    {"provider": "remotive", "gate": "relevant",
     "url": "https://remotive.com/api/remote-jobs?search=planner"},
    {"provider": "jobicy", "gate": "relevant",
     "url": "https://jobicy.com/api/v2/remote-jobs?count=100&tag=gis"},
    {"provider": "jobicy", "gate": "relevant",
     "url": "https://jobicy.com/api/v2/remote-jobs?count=100&tag=geospatial"},
    # Broad tags → geo gate (title must carry a geospatial signal).
    {"provider": "jobicy", "gate": "geo",
     "url": "https://jobicy.com/api/v2/remote-jobs?count=100&tag=data"},
    {"provider": "jobicy", "gate": "geo",
     "url": "https://jobicy.com/api/v2/remote-jobs?count=100&tag=analyst"},
    {"provider": "jobicy", "gate": "geo",
     "url": "https://jobicy.com/api/v2/remote-jobs?count=100&tag=python"},
    {"provider": "himalayas", "gate": "geo",
     "url": "https://himalayas.app/jobs/api?limit=200"},
    {"provider": "arbeitnow", "gate": "geo",
     "url": "https://www.arbeitnow.com/api/job-board-api"},
    {"provider": "remoteok", "gate": "geo",
     "url": "https://remoteok.com/api"},
]

AGGREGATOR_HOSTS: set[str] = {
    "indeed.com", "linkedin.com", "ziprecruiter.com", "glassdoor.com",
    "simplyhired.com", "monster.com", "careerbuilder.com", "adzuna.com",
    "jooble.org", "talent.com", "jobrapido.com", "lensa.com",
}

GIS_BOARD_HOSTS: set[str] = {
    "gisjobs.com", "gjc.org", "geosearch.com", "earthworks-jobs.com",
    "conservationjobboard.com", "governmentjobs.com", "clearancejobs.com",
}

# Indeed / LinkedIn / NeoGov / classic GIS boards — discovered via Firecrawl
# ``site:`` search (NOT scraped as listing pages). Direct Indeed fetches 403;
# LinkedIn is JS-walled; governmentjobs.com (NeoGov) has no public JSON API.
# These queries burn Firecrawl credits, so they run in their OWN small budget
# BEFORE the generic SEARCH_QUERIES sweep (Boston municipal lives here).
SITE_SCOPED_QUERIES: list[str] = [
    "site:indeed.com GIS Analyst Boston Massachusetts",
    "site:indeed.com GIS Specialist Massachusetts",
    "site:indeed.com Data Analyst GIS Boston",
    "site:indeed.com Transportation Planner Boston",
    "site:linkedin.com/jobs GIS Boston Massachusetts",
    "site:linkedin.com/jobs GIS Analyst Massachusetts",
    "site:linkedin.com/jobs Urban Planner Boston",
    "site:governmentjobs.com GIS Massachusetts",
    "site:governmentjobs.com GIS Boston",
    "site:governmentjobs.com Planner Massachusetts",
    "site:gisjobs.com Massachusetts",
    "site:gisjobs.com Boston",
    "site:gjc.org GIS",
    "site:earthworks-jobs.com GIS Massachusetts",
    "site:conservationjobboard.com GIS Massachusetts",
]

# Key-free HTML niche boards (parsed in nicheboards.py — no Firecrawl).
NICHE_BOARD_PAGES: list[dict] = [
    {"provider": "conservation",
     "url": "https://www.conservationjobboard.com/massachusetts"},
    {"provider": "conservation",
     "url": "https://www.conservationjobboard.com/maine"},
    {"provider": "conservation",
     "url": "https://www.conservationjobboard.com/new-hampshire"},
    {"provider": "conservation",
     "url": "https://www.conservationjobboard.com/rhode-island"},
    {"provider": "conservation",
     "url": "https://www.conservationjobboard.com/connecticut"},
    {"provider": "conservation",
     "url": "https://www.conservationjobboard.com/vermont"},
    {"provider": "conservation",
     "url": "https://www.conservationjobboard.com/region/remote"},
    {"provider": "conservation",
     "url": "https://www.conservationjobboard.com/gis-jobs"},
]

FREE_EMAIL_DOMAINS: set[str] = {
    "gmail.com", "yahoo.com", "outlook.com", "hotmail.com", "aol.com", "proton.me",
}

# --- Apply queue defaults ----------------------------------------------------
# No sprint scheduling (dropped 2026-08-02): the queue is simply the top
# eligible jobs, strongest first.
QUEUE_CAP = 50
MIN_TRUST_FOR_QUEUE = 45
MIN_WORTH_FOR_QUEUE = 40

# --- Firecrawl budgets --------------------------------------------------------
# The free plan allows ~20 requests/min and a small monthly credit pool; a
# refresh must never assume more. Queries are taken from the FRONT of the
# query lists, so keep them ordered by value.
FIRECRAWL_MAX_QUERIES = 16
FIRECRAWL_MAX_INTL_QUERIES = 6
FIRECRAWL_MAX_SITE_QUERIES = 10  # Indeed/LinkedIn/NeoGov/GIS-board site: searches
FIRECRAWL_MAX_EXTRACTS = 24
# Free-plan rate-limit spacing between Firecrawl search calls (seconds).
FIRECRAWL_SEARCH_PAUSE_S = 3.5

# Output locations (the contract the web app reads). Relative to pipeline/.
JOBS_JSON = "../web/public/data/jobs.json"
META_JSON = "../web/public/data/meta.json"
QUEUE_JSON = "../web/public/data/queue.json"
APPLICATIONS_JSON = "data/applications.json"
