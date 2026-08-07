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
]

# Per-refresh ceiling so a run can't burn the free tier.
ADZUNA_MAX_QUERIES = 20
ADZUNA_RESULTS_PER_PAGE = 50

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
    "site:indeed.com GIS Technician Boston OR Worcester OR Springfield",
    "site:indeed.com Data Analyst GIS Boston",
    "site:indeed.com Transportation Planner Boston",
    "site:indeed.com Urban Planner Massachusetts GIS",
    "site:indeed.com Environmental Analyst Massachusetts GIS",
    "site:linkedin.com/jobs GIS Boston Massachusetts",
    "site:linkedin.com/jobs GIS Analyst Massachusetts",
    "site:linkedin.com/jobs Urban Planner Boston",
    "site:governmentjobs.com GIS Massachusetts",
    "site:governmentjobs.com GIS Boston",
    "site:governmentjobs.com Planner Massachusetts",
    "site:governmentjobs.com GIS Coordinator Massachusetts",
    "site:gisjobs.com Massachusetts OR Boston",
    "site:gjc.org GIS Massachusetts OR Boston OR remote",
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
FIRECRAWL_MAX_QUERIES = 12
FIRECRAWL_MAX_INTL_QUERIES = 4
FIRECRAWL_MAX_SITE_QUERIES = 12  # Indeed/LinkedIn/NeoGov/GIS-board site: searches
FIRECRAWL_MAX_EXTRACTS = 36
# Dedicated candidate slots for site: sweeps so ATS/USAJOBS cannot starve them.
FIRECRAWL_SITE_CANDIDATE_RESERVE = 80
FIRECRAWL_SITE_CANDIDATE_FLOOR = 40
# Free-plan rate-limit spacing between Firecrawl search calls (seconds).
FIRECRAWL_SEARCH_PAUSE_S = 3.5

# After scope, keep every New England on-site/hybrid job, but cap how many
# remote-elsewhere postings can crowd the corpus. Without this the queue is
# dominated by Redlands/EU EO remote roles and local jobs feel "missing"
# even when a few exist.
REMOTE_ELSEWHERE_CAP = 25

# Output locations (the contract the web app reads). Relative to pipeline/.
JOBS_JSON = "../web/public/data/jobs.json"
META_JSON = "../web/public/data/meta.json"
QUEUE_JSON = "../web/public/data/queue.json"
APPLICATIONS_JSON = "data/applications.json"
