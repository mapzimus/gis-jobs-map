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

# --- Discovery: search queries (broad geospatial, USA + remote) --------------
# TODO(brontosaurus): tune these; a research agent should finalize the list.
SEARCH_QUERIES: list[str] = [
    "GIS Analyst",
    "Geospatial Developer",
    "Remote Sensing Scientist",
    "Cartographer",
    "Spatial Data Scientist",
    "Land Surveyor",
    "GIS Specialist",
    "Geospatial Data Engineer",
]

# --- USAJOBS occupational series for geospatial roles ------------------------
# 0150 Geography, 1370 Cartography, 1372 Geodesy/Geophysics, 1373 Land Surveying
USAJOBS_SERIES: list[str] = ["0150", "1370", "1372", "1373"]

# --- ATS canonical-source detection ------------------------------------------
# host substring -> ATS vendor name. See resolve.py for the public JSON APIs.
ATS_PATTERNS: dict[str, str] = {
    "boards.greenhouse.io": "greenhouse",
    "job-boards.greenhouse.io": "greenhouse",
    "jobs.lever.co": "lever",
    "jobs.ashbyhq.com": "ashby",
    "myworkdayjobs.com": "workday",
    "icims.com": "icims",
    "smartrecruiters.com": "smartrecruiters",
}

# Public, scrape-free JSON APIs (format with the company slug). These are the
# preferred path — clean data, no anti-bot fight.
ATS_API_TEMPLATES: dict[str, str] = {
    "greenhouse": "https://boards-api.greenhouse.io/v1/boards/{slug}/jobs?content=true",
    "lever": "https://api.lever.co/v0/postings/{slug}?mode=json",
    "ashby": "https://api.ashbyhq.com/posting-api/job-board/{slug}",
}

# Hosts that are pure aggregators — discovery hints only, never canonical.
AGGREGATOR_HOSTS: set[str] = {
    "indeed.com", "linkedin.com", "ziprecruiter.com", "glassdoor.com",
    "simplyhired.com", "monster.com", "careerbuilder.com", "adzuna.com",
    "jooble.org", "talent.com", "jobrapido.com", "lensa.com",
}

# Niche GIS boards — better than aggregators, still not the source of truth.
GIS_BOARD_HOSTS: set[str] = {
    "gisjobs.com", "gjc.org", "geosearch.com", "earthworks-jobs.com",
}

# Free-email providers — a negative trust signal for an employer "contact".
FREE_EMAIL_DOMAINS: set[str] = {
    "gmail.com", "yahoo.com", "outlook.com", "hotmail.com", "aol.com", "proton.me",
}

# Output locations (the contract the web app reads). Relative to pipeline/.
JOBS_JSON = "../web/public/data/jobs.json"
META_JSON = "../web/public/data/meta.json"
