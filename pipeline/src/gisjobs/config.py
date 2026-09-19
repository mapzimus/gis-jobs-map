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
# Google Programmable Search (free: 100 queries/day). Both halves required:
# the API key and the search engine id (cx) of an engine set to search the
# whole web. See gsearch.py for the two setup links.
GOOGLE_CSE_KEY = os.getenv("GOOGLE_CSE_KEY", "").strip().strip('"').strip("'")
GOOGLE_CSE_CX = os.getenv("GOOGLE_CSE_CX", "").strip().strip('"').strip("'")
USAJOBS_API_KEY = os.getenv("USAJOBS_API_KEY", "")
USAJOBS_EMAIL = os.getenv("USAJOBS_EMAIL", "")
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")
# Adzuna — free key from https://developer.adzuna.com/ (app id + key).
# Both halves are required. Prefer ONE GitHub Actions secret to avoid the
# half-configured failure mode: set ADZUNA_APP_ID to ``app_id:app_key``
# (colon or pipe). Separate ADZUNA_APP_KEY / ADZUNA_API_KEY still work.


def _parse_adzuna_pair(raw: str) -> tuple[str, str] | None:
    """Split ``id:key`` / ``id|key``; return None if it is not a pair."""
    text = (raw or "").strip()
    for sep in (":", "|"):
        if sep in text:
            left, right = text.split(sep, 1)
            left, right = left.strip(), right.strip()
            if left and right:
                return left, right
    return None


def _load_adzuna_credentials() -> tuple[str, str]:
    """Resolve Adzuna id + key from env (combined or separate)."""
    for name in ("ADZUNA_CREDENTIALS", "ADZUNA_APP_ID", "ADZUNA_APPID"):
        paired = _parse_adzuna_pair(os.getenv(name, "") or "")
        if paired:
            return paired
    app_id = (os.getenv("ADZUNA_APP_ID") or os.getenv("ADZUNA_APPID") or "").strip()
    app_key = (
        os.getenv("ADZUNA_APP_KEY")
        or os.getenv("ADZUNA_API_KEY")
        or os.getenv("ADZUNA_KEY")
        or ""
    ).strip()
    return app_id, app_key


ADZUNA_APP_ID, ADZUNA_APP_KEY = _load_adzuna_credentials()

# --- Free / freemium job APIs (optional; skip when unset) --------------------
# JSearch wraps Google for Jobs via RapidAPI — closest thing to a "Google jobs
# API". Free RapidAPI tier is enough for a daily refresh if queries stay tight.
JSEARCH_API_KEY = (
    os.getenv("JSEARCH_API_KEY")
    or os.getenv("RAPIDAPI_KEY")
    or os.getenv("X_RAPIDAPI_KEY")
    or ""
).strip().strip('"').strip("'")
JOOBLE_API_KEY = os.getenv("JOOBLE_API_KEY", "").strip().strip('"').strip("'")
FINDWORK_API_KEY = os.getenv("FINDWORK_API_KEY", "").strip().strip('"').strip("'")
CAREERONESTOP_USER_ID = (
    os.getenv("CAREERONESTOP_USER_ID") or os.getenv("CAREERONESTOP_USERID") or ""
).strip().strip('"').strip("'")
CAREERONESTOP_API_KEY = (
    os.getenv("CAREERONESTOP_API_KEY")
    or os.getenv("CAREERONESTOP_TOKEN")
    or ""
).strip().strip('"').strip("'")
# If the Bearer token was pasted as "Bearer xxx", keep only xxx.
if CAREERONESTOP_API_KEY.lower().startswith("bearer "):
    CAREERONESTOP_API_KEY = CAREERONESTOP_API_KEY[7:].strip()
if JSEARCH_API_KEY.lower().startswith("bearer "):
    JSEARCH_API_KEY = JSEARCH_API_KEY[7:].strip()

# --- Apify (Indeed / LinkedIn scrapers) --------------------------------------
# Token: https://console.apify.com/settings/integrations
# Prefer saved Tasks (configure queries in the Apify UI), then Actors.
APIFY_TOKEN = (
    os.getenv("APIFY_TOKEN")
    or os.getenv("APIFY_API_TOKEN")
    or os.getenv("APIFY_API_KEY")
    or ""
).strip().strip('"').strip("'")
APIFY_INDEED_TASK = (
    os.getenv("APIFY_INDEED_TASK") or os.getenv("APIFY_INDEED_TASK_ID") or ""
).strip()
APIFY_LINKEDIN_TASK = (
    os.getenv("APIFY_LINKEDIN_TASK") or os.getenv("APIFY_LINKEDIN_TASK_ID") or ""
).strip()
APIFY_INDEED_ACTOR = (
    os.getenv("APIFY_INDEED_ACTOR") or os.getenv("APIFY_INDEED_ACTOR_ID") or ""
).strip()
APIFY_LINKEDIN_ACTOR = (
    os.getenv("APIFY_LINKEDIN_ACTOR") or os.getenv("APIFY_LINKEDIN_ACTOR_ID") or ""
).strip()
# last = read latest SUCCEEDED dataset (default, cheap). run = start a new scrape.
APIFY_MODE = (os.getenv("APIFY_MODE") or "last").strip().lower()
if APIFY_MODE not in ("last", "run"):
    APIFY_MODE = "last"
try:
    APIFY_MAX_ITEMS = max(1, int(os.getenv("APIFY_MAX_ITEMS") or "120"))
except ValueError:
    APIFY_MAX_ITEMS = 120
try:
    APIFY_RUN_TIMEOUT_S = max(60, int(os.getenv("APIFY_RUN_TIMEOUT_S") or "600"))
except ValueError:
    APIFY_RUN_TIMEOUT_S = 600
# Optional JSON merged into Actor input when APIFY_MODE=run (Tasks use saved input).
APIFY_ACTOR_INPUT_JSON = (os.getenv("APIFY_ACTOR_INPUT_JSON") or "").strip()
APIFY_SEARCH_QUERIES: list[str] = [
    "GIS Analyst",
    "GIS Specialist",
    "Geospatial Analyst",
    "GIS Technician",
    "Cartographer",
    "Remote Sensing",
    "GIS Coordinator",
    "Municipal GIS",
    "Transportation Planner",
    "Environmental Planner",
]
APIFY_SEARCH_LOCATIONS: list[str] = [
    "Massachusetts",
    "Boston, MA",
    "New Hampshire",
    "Rhode Island",
    "Connecticut",
    "Maine",
    "Vermont",
    "Remote",
]

JSEARCH_BASE_URL = "https://jsearch.p.rapidapi.com/search"
JOOBLE_BASE_URL = "https://jooble.org/api"
FINDWORK_BASE_URL = "https://findwork.dev/api/jobs/"
CAREERONESTOP_BASE_URL = "https://api.careeronestop.org/v1/jobsearch"
THEMUSE_BASE_URL = "https://www.themuse.com/api/public/jobs"

# Short, high-value query lists — free tiers are call-limited.
JSEARCH_QUERIES: list[str] = [
    "GIS Analyst",
    "GIS Specialist",
    "Geospatial Analyst",
    "GIS Technician",
    "Cartographer",
    "Remote Sensing Analyst",
    "GIS Developer",
    "Urban Planner GIS",
    "Transportation Planner",
    "Emergency Management GIS",
    "LLM Engineer",
    "AI Engineer",
    "Machine Learning Engineer",
    "Full Stack Engineer SaaS",
    "Generative AI Engineer",
]
JSEARCH_MAX_QUERIES = 12

# Non-US Google-for-Jobs countries (ISO 3166-1 alpha-2). Remote-only sweeps
# find employers that hire worldwide — Max's intl-remote lane (Europe + Asia +
# other English-speaking markets).
JSEARCH_INTL_COUNTRIES: list[str] = [
    # Europe
    "gb", "de", "nl", "fr", "ie", "pt", "fi", "se", "es", "it",
    "be", "ch", "at", "dk", "no", "pl", "cz", "ee",
    # Americas / ANZ
    "ca", "au", "nz",
    # Asia / Middle East (remote-friendly tech hubs)
    "in", "sg", "jp", "kr", "hk", "tw", "ph", "my", "id", "ae",
]
JSEARCH_INTL_QUERIES: list[str] = [
    "GIS Analyst remote",
    "Geospatial Engineer remote",
    "GIS Developer remote",
    "Cartographer remote",
    "Remote Sensing Analyst",
    "PostGIS remote",
    "Mapbox remote",
    "LLM Engineer remote",
    "AI Engineer remote",
    "Machine Learning Engineer remote",
]
JSEARCH_INTL_MAX_QUERIES = 8

JOOBLE_QUERIES: list[str] = [
    "GIS Analyst",
    "GIS Specialist",
    "geospatial",
    "cartographer",
    "remote sensing",
    "urban planner",
    "transportation planner",
    "LLM engineer",
    "AI engineer",
    "machine learning engineer",
    "full stack SaaS",
]
JOOBLE_MAX_QUERIES = 10

# Location strings for Jooble — US NE first, then remote / Europe / worldwide
# so intl remote is not starved by Massachusetts-only passes.
JOOBLE_LOCATIONS: list[str] = [
    "",
    "Massachusetts",
    "Boston, MA",
    "New Hampshire",
    "Remote",
    "Europe",
    "United Kingdom",
    "Germany",
    "Netherlands",
    "France",
    "Spain",
    "Italy",
    "Poland",
    "Switzerland",
    "Portugal",
    "Finland",
    "Sweden",
    "Canada",
    "Australia",
    "Asia",
    "India",
    "Singapore",
    "Japan",
    "South Korea",
    "Philippines",
    "United Arab Emirates",
    "Worldwide",
]

FINDWORK_QUERIES: list[str] = [
    "GIS",
    "geospatial",
    "cartograph",
    "remote sensing",
    "LLM",
    "machine learning",
    "full stack",
]
FINDWORK_MAX_QUERIES = 7

CAREERONESTOP_QUERIES: list[str] = [
    "GIS Analyst",
    "GIS Specialist",
    "GIS Technician",
    "Cartographer",
    "Geospatial",
    "Urban Planner",
    "Transportation Planner",
    "Emergency Management",
]
CAREERONESTOP_MAX_QUERIES = 8

# --- Personal search scope: New England on-site + remote anywhere ------------
NEW_ENGLAND_STATES: frozenset[str] = frozenset({"CT", "MA", "ME", "NH", "RI", "VT"})

NEW_ENGLAND_CITIES: list[str] = [
    "Boston", "Cambridge", "Worcester", "Springfield",
    "Providence", "Hartford", "New Haven", "Portland ME",
    "Burlington VT", "Manchester NH", "Concord NH", "Augusta ME",
]

# Discovery queries: GIS + GIS-adjacent, biased toward New England and remote.
# Ordered by value — the search sweep only runs the first
# GOOGLE_CSE_MAX_GENERAL_QUERIES, so Boston/NE adjacent lanes (data, planning,
# municipal) are interleaved UP FRONT with core GIS.
#
# Taxonomy mirrors docs/search-profile.md (GEO CAREERS + Max's Indeed titles).
# Keep this list LARGE — unused tails are free; the budget just takes the front.
SEARCH_QUERIES: list[str] = [
    # --- Budget window 1: Salem-commutable core GIS + municipal --------------
    "GIS Analyst Massachusetts",
    "GIS Specialist Boston",
    "GIS Technician Massachusetts",
    "GIS Coordinator New England",
    "municipal GIS Massachusetts",
    "GIS Analyst Boston OR Worcester OR Springfield",
    "GIS Specialist Massachusetts OR New Hampshire OR Rhode Island",
    "Geospatial Analyst Boston Massachusetts",
    "GIS Developer Massachusetts",
    "Mapping Analyst Massachusetts",
    "GIS Manager Massachusetts",
    "GIS Intern Massachusetts",
    "Cartographer New England",
    "Geospatial Intelligence Analyst Massachusetts",
    # --- Budget window 1b: AI / LLM / SaaS / full-stack (R4) ----------------
    "LLM Engineer Boston",
    "AI Engineer Massachusetts",
    "Machine Learning Engineer Boston",
    "Full Stack Engineer Boston Massachusetts",
    "SaaS Engineer Boston",
    "Generative AI Engineer Massachusetts",
    "Prompt Engineer Boston",
    "MLOps Engineer Massachusetts",
    "Forward Deployed Engineer Boston",
    "AI Software Engineer Massachusetts",
    "Full Stack Developer SaaS Boston",
    "LLM Engineer remote",
    "AI Engineer remote",
    "Machine Learning Engineer remote",
    "Full Stack Engineer remote SaaS",
    "Generative AI remote",
    # --- Budget window 1c: planning / environmental / transportation --------
    "Transportation Planner Boston",
    "Urban Planner Massachusetts",
    "Environmental Analyst Massachusetts",
    "Regional Planner Massachusetts",
    "Community Development Analyst Boston",
    "Environmental Planner Massachusetts",
    "Land Use Planner Massachusetts",
    "Transit Planner Boston",
    "Transportation Analyst Massachusetts",
    "Environmental Scientist GIS Massachusetts",
    "Floodplain Manager Massachusetts",
    "Climate Resilience Analyst Boston",
    "Coastal Planner Massachusetts",
    "MPO planner Massachusetts",
    "Community Planner Massachusetts GIS",
    # --- Budget window 1c: data / BI / intel (geo-flavored when possible) ---
    "Data Analyst Boston Massachusetts GIS",
    "Data Analyst geospatial Massachusetts",
    "Business Intelligence Analyst Boston",
    "Spatial Data Scientist Massachusetts",
    "Intelligence Analyst Massachusetts",
    "Crime Analyst Massachusetts GIS",
    "Operations Analyst Boston Massachusetts",
    "Business Analyst GIS Massachusetts",
    "Location Analytics Massachusetts",
    "Site Selection Analyst Boston",
    "Data Scientist geospatial Massachusetts",
    "SQL Analyst GIS Boston",
    # --- Budget window 1d: emergency management + utilities -----------------
    "Emergency Management Specialist Massachusetts",
    "Emergency Preparedness Coordinator Massachusetts",
    "Hazard Mitigation Planner Massachusetts",
    "Emergency Management GIS Massachusetts",
    "Disaster Recovery Specialist Massachusetts",
    "NG911 GIS Massachusetts",
    "Public Safety GIS Analyst Massachusetts",
    "Utility GIS Analyst Massachusetts",
    "Asset Management Analyst GIS Massachusetts",
    "Outage Management Analyst Massachusetts",
    "Distribution Planner GIS Massachusetts",
    "Water GIS Technician Massachusetts",
    "Fiber Network Planner Massachusetts",
    "Vegetation Management GIS Massachusetts",
    # --- Budget window 1e: consulting / civil / EO employers in NE ----------
    "GIS Consultant Massachusetts",
    "municipal GIS consultant Massachusetts",
    "Geospatial Consultant Boston",
    "Civil GIS Analyst Massachusetts",
    "Environmental GIS Specialist New England",
    "CAD GIS Technician Massachusetts",
    "BIM GIS Massachusetts",
    "Survey Technician GIS Massachusetts",
    "Geomatics Massachusetts",
    "Photogrammetrist New England",
    "LiDAR Analyst Massachusetts",
    "Remote Sensing Analyst Massachusetts",
    # --- Spillover: remote / contract (runs when rate limit allows) ---------
    "GIS Analyst remote",
    "Geospatial Analyst remote",
    "Geospatial Developer remote",
    "Geospatial Data Engineer remote",
    "Spatial Data Scientist remote",
    "Remote Sensing Analyst remote",
    "LiDAR Analyst remote",
    "Photogrammetrist remote",
    "Cartographer remote",
    "GIS Developer remote",
    "GIS contract remote",
    "freelance GIS specialist remote",
    "Emergency Management remote GIS",
    "Utility GIS remote",
    "Transportation Planner remote",
    "Data Analyst geospatial remote",
    "GEOINT Analyst remote Massachusetts",
    "ArcGIS Online Administrator remote",
    "PostGIS Developer remote",
    "Mapbox Engineer remote",
]

# International remote — open-web searches without a US country bias.
REMOTE_INTL_QUERIES: list[str] = [
    "remote GIS Analyst",
    "remote Geospatial Engineer",
    "remote GIS Specialist",
    "remote Cartographer",
    "remote Spatial Data Scientist",
    "remote Sensing Analyst",
    "remote Data Analyst geospatial",
    "work from home GIS",
    "remote GIS Developer",
    "remote LiDAR Analyst",
    "remote Photogrammetrist",
    "remote Geospatial Data Engineer",
    "remote Emergency Management GIS",
    "remote Utility GIS Analyst",
    "remote ArcGIS Developer",
    "worldwide remote GIS",
    "remote LLM Engineer",
    "remote AI Engineer",
    "remote Machine Learning Engineer",
    "remote Full Stack SaaS",
    "remote Generative AI Engineer",
    "remote Forward Deployed Engineer",
]

# --- USAJOBS occupational series for geospatial + adjacent-lane roles --------
# 0150 Geography, 1370 Cartography, 1371 Cartographic Technician,
# 1372 Geodesy/Geophysics, 1373 Land Surveying, plus the broadened lanes:
# 0020 Community Planning, 1560 Data Science (docs/search-profile.md).
USAJOBS_SERIES: list[str] = [
    "0150", "1370", "1371", "1372", "1373", "0020", "1560",
    # 0089 Emergency Management — the federal home of the FEMA/ICS lane, and
    # the series FEMA Region 1 (Boston) hires into.
    "0089",
    # 0301 Misc Administration & Program — where a lot of agency "GIS
    # Coordinator" and analyst roles are actually classified.
    "0301",
    # 1301 General Physical Science — USGS/NOAA geospatial work lands here.
    "1301",
]

# USAJOBS location names that map to New England (plus nationwide telework).
USAJOBS_LOCATIONS: list[str] = [
    "Massachusetts", "Connecticut", "Maine", "New Hampshire",
    "Rhode Island", "Vermont", "Boston, Massachusetts",
]

# --- Adzuna: the New England surface -----------------------------------------
# Board enumeration cannot reach New England's actual GIS employers — towns,
# state agencies, water authorities and engineering consultancies live on
# NeoGov/iCIMS/ADP/in-house systems with no free public API. A probe of 57 such
# employers across every vendor this pipeline speaks found 3 live boards and 1
# geospatial role. Adzuna has already integrated those systems.
ADZUNA_COUNTRY = "us"
ADZUNA_MAX_DAYS_OLD = 45

# (what, where, distance_km). Few, wide queries rather than many narrow ones —
# the free tier is call-limited, and generous radii from five anchors blanket
# New England without a query per town. 100km from Boston reaches Worcester,
# Providence and southern NH; Hartford covers CT; the rest pick up northern NE.
ADZUNA_QUERIES: list[tuple[str, str, int]] = [
    # Core GIS, the whole region.
    ("GIS", "Boston, MA", 100),
    ("GIS", "Hartford, CT", 80),
    ("GIS", "Portland, ME", 120),
    ("GIS", "Burlington, VT", 120),
    ("GIS", "Manchester, NH", 80),
    # Geospatial phrasing that "GIS" alone misses.
    ("geospatial", "Boston, MA", 100),
    ("cartography surveying", "Boston, MA", 100),
    # Adjacent lanes: the GIS work sits inside these titles at consultancies
    # and planning agencies, which is where much of New England's spatial
    # work actually happens.
    ("environmental analyst GIS", "Boston, MA", 100),
    ("urban planner GIS", "Boston, MA", 100),
    ("transportation planning GIS", "Boston, MA", 100),
    ("remote sensing", "Boston, MA", 120),
    # Transferable lanes. GIS is the working tool in all of these, and the
    # titles usually don't say so — which is exactly why a "GIS"-only search
    # never surfaced them.
    ("emergency management", "Boston, MA", 100),
    ("emergency management", "Hartford, CT", 80),
    ("utility GIS asset management", "Boston, MA", 100),
    ("outage management distribution", "Boston, MA", 100),
    ("data analyst", "Salem, MA", 60),
    ("business analyst", "Salem, MA", 60),
    ("operations analyst", "Boston, MA", 80),
    # AI / LLM / SaaS / full-stack (R4) — Max's shipped SaaS + heavy LLM work.
    ("LLM engineer", "Boston, MA", 80),
    ("AI engineer", "Boston, MA", 80),
    ("machine learning engineer", "Boston, MA", 80),
    ("full stack engineer", "Boston, MA", 60),
    ("SaaS engineer", "Boston, MA", 60),
    ("generative AI", "Boston, MA", 80),
]

# Per-refresh ceiling so a run can't burn the free tier.
ADZUNA_MAX_QUERIES = 26
ADZUNA_RESULTS_PER_PAGE = 50

# International Adzuna countries — remote-keyword queries only. On-site abroad
# is out of scope (docs/search-profile.md); we still gate at discovery so the
# free-tier budget is not spent on London office roles Max cannot take.
# Country codes match Adzuna's path segment. Asia coverage is thinner on
# Adzuna (in/sg); JSearch + Jooble carry JP/KR/PH/etc.
ADZUNA_INTL_COUNTRIES: list[str] = [
    # Europe
    "gb", "de", "nl", "fr", "at", "pl", "it", "es", "be", "ch",
    # Americas / ANZ / Africa
    "ca", "au", "nz", "za", "br",
    # Asia
    "in", "sg",
]
ADZUNA_INTL_QUERIES: list[str] = [
    "GIS remote",
    "geospatial remote",
    "cartographer remote",
    "remote sensing",
    "GIS developer remote",
    "PostGIS remote",
    "LLM engineer remote",
    "AI engineer remote",
    "machine learning engineer remote",
]
ADZUNA_INTL_MAX_QUERIES = 6
ADZUNA_INTL_MAX_PER_COUNTRY = 20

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
    "jobs.jobvite.com": "jobvite",
}

ATS_API_TEMPLATES: dict[str, str] = {
    "greenhouse": "https://boards-api.greenhouse.io/v1/boards/{slug}/jobs?content=true",
    "lever": "https://api.lever.co/v0/postings/{slug}?mode=json",
    "ashby": "https://api.ashbyhq.com/posting-api/job-board/{slug}?includeCompensation=true",
}

# --- ATS BOARD REGISTRY (key-free discovery) ---------------------------------
# Employers whose own job boards we enumerate directly. Every row from a
# board is a verified employer source by construction, and none of it needs
# a key — a bare checkout and CI both get real jobs.
#
# Every slug below was verified live. A dead slug is harmless (fetch_board
# logs and returns nothing), but keep the list honest: each entry costs HTTP
# round trips per refresh.
#
# Slug shapes per vendor:
#   greenhouse / lever / ashby / bamboo  board id           ("esri")
#   workday                              tenant:wdhost:site ("draper:wd5:Draper_Careers")
#   icims                                tenant host prefix ("careers-geosyntec")
#   jibe                                 careers host       ("careers.trccompanies.com")
#   jobvite                              company id         ("camsyscareers")
#   html                                 key into HTML_BOARDS below
#
# (vendor, board slug, employer display name)
ATS_BOARDS: list[tuple[str, str, str]] = [
    # --- New England employers from the real search (docs/search-profile.md)
    ("icims", "careers-geosyntec", "Geosyntec Consultants"),
    ("jibe", "careers.trccompanies.com", "TRC Companies"),
    ("jibe", "careers.bowman.com", "Bowman Consulting"),
    ("jobvite", "camsyscareers", "Cambridge Systematics"),
    ("workday", "draper:wd5:Draper_Careers", "Draper"),
    ("lever", "woodardcurran", "Woodard & Curran"),
    ("bamboo", "chloris", "Chloris Geospatial"),
    ("html", "worcester", "City of Worcester"),
    ("html", "landtech", "LandTech Consultants"),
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
    # MITRE moved its careers site to Phenom (careers.mitre.org); the old
    # Workday tenant "mitre:wd5:MITRE" answers with zero postings. No
    # key-free list API yet — reach it through the site: search sweep.
]

# Plain HTML careers pages ("html" vendor). ``link_pattern`` is a regex
# whose one group is the job link (relative or absolute); the anchor text is
# the title. Verified live 2026-09-19.
HTML_BOARDS: dict[str, dict[str, str]] = {
    "worcester": {
        "list_url": "https://www.worcesterma.gov/human-resources/employment-opportunities",
        "link_pattern": r"/human-resources/employment-opportunities/[a-z0-9-]+/\d+",
        "location": "Worcester, MA",
    },
    "landtech": {
        "list_url": "https://www.landtechinc.com/careers/",
        "link_pattern": r"(?:https://www\.landtechinc\.com)?/careers/[a-z0-9-]+/?",
        "title": "slug",  # cards keep the title outside the link
        "location": "Westford, MA",
    },
}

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
    # Geo toolchain / intel — country-agnostic Remotive searches (intl remote).
    {"provider": "remotive", "gate": "relevant",
     "url": "https://remotive.com/api/remote-jobs?search=postgis"},
    {"provider": "remotive", "gate": "relevant",
     "url": "https://remotive.com/api/remote-jobs?search=mapbox"},
    {"provider": "remotive", "gate": "relevant",
     "url": "https://remotive.com/api/remote-jobs?search=geoint"},
    {"provider": "remotive", "gate": "relevant",
     "url": "https://remotive.com/api/remote-jobs?search=lidar"},
    {"provider": "remotive", "gate": "relevant",
     "url": "https://remotive.com/api/remote-jobs?search=photogrammetr"},
    {"provider": "remotive", "gate": "relevant",
     "url": "https://remotive.com/api/remote-jobs?search=qgis"},
    {"provider": "remotive", "gate": "relevant",
     "url": "https://remotive.com/api/remote-jobs?search=openstreetmap"},
    {"provider": "remotive", "gate": "relevant",
     "url": "https://remotive.com/api/remote-jobs?search=satellite"},
    # AI / LLM / SaaS lane (R4) — Remotive search is free and uncapped by us.
    {"provider": "remotive", "gate": "relevant",
     "url": "https://remotive.com/api/remote-jobs?search=llm"},
    {"provider": "remotive", "gate": "relevant",
     "url": "https://remotive.com/api/remote-jobs?search=machine%20learning"},
    {"provider": "remotive", "gate": "relevant",
     "url": "https://remotive.com/api/remote-jobs?search=artificial%20intelligence"},
    {"provider": "remotive", "gate": "relevant",
     "url": "https://remotive.com/api/remote-jobs?search=full%20stack"},
    {"provider": "remotive", "gate": "relevant",
     "url": "https://remotive.com/api/remote-jobs?search=saas"},
    {"provider": "remotive", "gate": "relevant",
     "url": "https://remotive.com/api/remote-jobs?search=generative%20ai"},
    {"provider": "jobicy", "gate": "relevant",
     "url": "https://jobicy.com/api/v2/remote-jobs?count=100&tag=gis"},
    {"provider": "jobicy", "gate": "relevant",
     "url": "https://jobicy.com/api/v2/remote-jobs?count=100&tag=geospatial"},
    {"provider": "jobicy", "gate": "relevant",
     "url": "https://jobicy.com/api/v2/remote-jobs?count=100&tag=ai"},
    {"provider": "jobicy", "gate": "relevant",
     "url": "https://jobicy.com/api/v2/remote-jobs?count=100&tag=machine-learning"},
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
    "themuse.com", "www.themuse.com", "findwork.dev",
    "careeronestop.org", "www.careeronestop.org",
}

GIS_BOARD_HOSTS: set[str] = {
    "gisjobs.com", "gjc.org", "geosearch.com", "earthworks-jobs.com",
    "conservationjobboard.com", "governmentjobs.com", "clearancejobs.com",
    "ravensroles.com", "www.ravensroles.com",
}

# NeoGov / classic GIS boards — discovered via ``site:`` web search (NOT
# scraped as listing pages: governmentjobs.com has no public JSON API, but
# its job pages carry JobPosting data the extractor reads). The Indeed and
# LinkedIn entries are kept for reference only; discover.py skips them,
# because a hit there is an untraceable aggregator URL. Site queries run in
# their OWN reserved budget BEFORE the generic SEARCH_QUERIES sweep.
# Ordered by value; GOOGLE_CSE_MAX_SITE_QUERIES takes from the front.
SITE_SCOPED_QUERIES: list[str] = [
    # --- Indeed: core GIS + municipal (highest yield for NE towns) ----------
    "site:indeed.com GIS Analyst Boston Massachusetts",
    "site:indeed.com GIS Specialist Massachusetts",
    "site:indeed.com GIS Technician Boston OR Worcester OR Springfield",
    "site:indeed.com GIS Coordinator Massachusetts",
    "site:indeed.com GIS Analyst New Hampshire OR Rhode Island",
    "site:indeed.com municipal GIS Massachusetts",
    "site:indeed.com Geospatial Analyst Boston",
    "site:indeed.com GIS Developer Massachusetts",
    "site:indeed.com Cartographer Massachusetts",
    "site:indeed.com Mapping Technician Massachusetts",
    # --- Indeed: AI / LLM / SaaS / full-stack (R4) ---------------------------
    "site:indeed.com LLM Engineer Boston",
    "site:indeed.com AI Engineer Massachusetts",
    "site:indeed.com Machine Learning Engineer Boston",
    "site:indeed.com Full Stack Engineer Boston",
    "site:indeed.com SaaS Engineer Boston",
    "site:indeed.com Generative AI Massachusetts",
    "site:indeed.com MLOps Engineer Massachusetts",
    "site:indeed.com Forward Deployed Engineer Boston",
    "site:indeed.com Full Stack Developer SaaS Massachusetts",
    "site:indeed.com Prompt Engineer Boston",
    # --- Indeed: planning / environment / transportation --------------------
    "site:indeed.com Transportation Planner Boston",
    "site:indeed.com Urban Planner Massachusetts GIS",
    "site:indeed.com Environmental Analyst Massachusetts GIS",
    "site:indeed.com Environmental Planner Massachusetts",
    "site:indeed.com Regional Planner Massachusetts",
    "site:indeed.com Community Development Massachusetts GIS",
    "site:indeed.com Transit Planner Boston",
    "site:indeed.com Land Use Planner Massachusetts",
    # --- Indeed: data + EM + utilities (geo-anchored) -----------------------
    "site:indeed.com Data Analyst GIS Boston",
    "site:indeed.com Spatial Data Scientist Massachusetts",
    "site:indeed.com Intelligence Analyst Massachusetts GIS",
    "site:indeed.com Emergency Management Massachusetts GIS",
    "site:indeed.com Emergency Preparedness Massachusetts",
    "site:indeed.com Hazard Mitigation Massachusetts",
    "site:indeed.com Utility GIS Massachusetts",
    "site:indeed.com Asset Management GIS Massachusetts",
    "site:indeed.com Outage Management Massachusetts",
    "site:indeed.com Water GIS Massachusetts",
    "site:indeed.com LiDAR Massachusetts",
    "site:indeed.com Remote Sensing Massachusetts",
    "site:indeed.com Photogrammetr Massachusetts",
    "site:indeed.com Survey GIS Massachusetts",
    # --- LinkedIn -----------------------------------------------------------
    "site:linkedin.com/jobs GIS Boston Massachusetts",
    "site:linkedin.com/jobs GIS Analyst Massachusetts",
    "site:linkedin.com/jobs Urban Planner Boston",
    "site:linkedin.com/jobs AI Engineer Boston",
    "site:linkedin.com/jobs LLM Engineer Massachusetts",
    "site:linkedin.com/jobs Machine Learning Engineer Boston",
    "site:linkedin.com/jobs Full Stack Engineer Boston",
    "site:linkedin.com/jobs SaaS Engineer Massachusetts",
    "site:linkedin.com/jobs Geospatial Analyst Massachusetts",
    "site:linkedin.com/jobs Transportation Planner Boston",
    "site:linkedin.com/jobs Environmental Planner Massachusetts",
    "site:linkedin.com/jobs GIS Coordinator Massachusetts",
    "site:linkedin.com/jobs Emergency Management Massachusetts",
    "site:linkedin.com/jobs Utility GIS Massachusetts",
    "site:linkedin.com/jobs Data Analyst GIS Boston",
    "site:linkedin.com/jobs Remote Sensing Massachusetts",
    "site:linkedin.com/jobs Cartographer Massachusetts",
    # LinkedIn intl / worldwide remote (skipped by discover.py; see above).
    "site:linkedin.com/jobs GIS remote",
    "site:linkedin.com/jobs Geospatial Analyst remote",
    "site:linkedin.com/jobs GIS Developer remote",
    "site:linkedin.com/jobs Cartographer remote",
    "site:linkedin.com/jobs Remote Sensing Analyst remote",
    "site:linkedin.com/jobs geospatial Europe remote",
    "site:linkedin.com/jobs GIS United Kingdom remote",
    "site:linkedin.com/jobs geospatial Canada remote",
    "site:linkedin.com/jobs PostGIS remote",
    "site:linkedin.com/jobs Mapbox engineer remote",
    "site:linkedin.com/jobs GEOINT remote",
    "site:linkedin.com/jobs LLM Engineer remote",
    "site:linkedin.com/jobs AI Engineer remote geospatial",
    # --- NeoGov / governmentjobs (MA town & state GIS) ----------------------
    "site:governmentjobs.com GIS Massachusetts",
    "site:governmentjobs.com GIS Boston",
    "site:governmentjobs.com Planner Massachusetts",
    "site:governmentjobs.com GIS Coordinator Massachusetts",
    "site:governmentjobs.com GIS Technician Massachusetts",
    "site:governmentjobs.com GIS Analyst Massachusetts",
    "site:governmentjobs.com Emergency Management Massachusetts",
    "site:governmentjobs.com Community Development Massachusetts",
    "site:governmentjobs.com GIS New Hampshire",
    "site:governmentjobs.com GIS Rhode Island",
    "site:governmentjobs.com GIS Connecticut",
    "site:governmentjobs.com GIS Maine OR Vermont",
    # --- Niche GIS / conservation boards ------------------------------------
    "site:gisjobs.com Massachusetts OR Boston",
    "site:gisjobs.com GIS remote OR Massachusetts",
    "site:gjc.org GIS Massachusetts OR Boston OR remote",
    "site:earthworks-jobs.com GIS Massachusetts",
    "site:earthworks-jobs.com GIS remote",
    "site:conservationjobboard.com GIS Massachusetts",
    "site:conservationjobboard.com Planner Massachusetts",
    "site:clearancejobs.com GIS Massachusetts OR Boston",
]

# Raven's Roles — public GIS / env / natural-resources dump (no key).
# https://www.ravensroles.com/api/jobs — NeoGov + agency listings with lat/lng.
RAVENS_ROLES_API_URL = "https://www.ravensroles.com/api/jobs"

# Key-free HTML niche boards (parsed in nicheboards.py).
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

# --- Google search budget -----------------------------------------------------
# The Programmable Search JSON API is free for 100 queries a day and one
# refresh is one day's spend. Queries are taken from the FRONT of the query
# lists, so keep them ordered by value. The caps below sum to under 100 with
# a little slack for retries.
GOOGLE_CSE_MAX_QUERIES = 95          # hard daily ceiling across everything
GOOGLE_CSE_MAX_SITE_QUERIES = 24     # NeoGov / GIS-board site: searches
GOOGLE_CSE_MAX_GENERAL_QUERIES = 20  # open-web New England + remote keywords
GOOGLE_CSE_MAX_INTL_QUERIES = 6
GOOGLE_CSE_MAX_MATCHES = 30          # direct-source lookups for aggregator rows
# Dedicated candidate slots for site: sweeps so ATS/USAJOBS cannot starve them.
GOOGLE_CSE_SITE_CANDIDATE_RESERVE = 100
GOOGLE_CSE_SITE_CANDIDATE_FLOOR = 50

# After scope, keep every New England on-site/hybrid job, but cap how many
# remote-elsewhere postings can crowd the corpus. Raised 25 → 100 → 250:
# Jooble alone returns 500+ gated remotes; a cap of 100 forced ~230-job
# corpora even when discovery found more (Actions funnel: scope 252 →
# balance 230 under the old cap of 100).
REMOTE_ELSEWHERE_CAP = 250

# Cap how many AI / LLM / full-stack (R4) roles can crowd the exported corpus.
# Jooble alone was returning ~90+ Boston "AI Engineer" hits that buried GIS.
# Prefer titles with a geospatial signal; keep a slice of pure AI for the R4 lane.
AI_SOFTWARE_CAP = 30

# Output locations (the contract the web app reads). Relative to pipeline/.
JOBS_JSON = "../web/public/data/jobs.json"
META_JSON = "../web/public/data/meta.json"
QUEUE_JSON = "../web/public/data/queue.json"
APPLICATIONS_JSON = "data/applications.json"
