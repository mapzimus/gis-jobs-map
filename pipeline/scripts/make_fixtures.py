"""Generate fixture jobs.json/meta.json for web-app development.

Until discover/extract go live (they need API keys), this gives the web app a
realistic dataset that exercises the whole contract: every record passes
through the REAL enrichment path (geocode -> redflag scan -> trust score ->
stable id) and the REAL exporter, so the files match what the pipeline will
eventually produce. Run from pipeline/:

    uv run python scripts/make_fixtures.py
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

from gisjobs.export import export
from gisjobs.models import Job, SourceType
from gisjobs.pipeline import _enrich

WEB_DATA = Path(__file__).resolve().parents[2] / "web" / "public" / "data"

BOILERPLATE = (
    " Responsibilities include maintaining spatial datasets, producing "
    "cartographic products, supporting field data collection, and "
    "collaborating with planners and engineers. Experience with ArcGIS Pro, "
    "QGIS, PostGIS, and Python (arcpy/geopandas) preferred. Benefits include "
    "health insurance, retirement matching, and professional development."
)


def days_ago(n: int) -> str:
    return (datetime.now(timezone.utc) - timedelta(days=n)).strftime("%Y-%m-%d")


# (title, employer, category, source_type, ats, city, state, remote,
#  salary_min, salary_max, posted_days_ago, description_lead)
SAMPLES = [
    ("GIS Analyst", "Esri", "gis", "ats", "lever", "Redlands", "CA", False, 75000, 95000, 4,
     "Support the ArcGIS Living Atlas team with data curation and QA."),
    ("Senior GIS Developer", "Esri", "geo_dev", "ats", "lever", "Redlands", "CA", False, 120000, 150000, 12,
     "Build web mapping applications on the ArcGIS Maps SDK for JavaScript."),
    ("Cartographer", "U.S. Geological Survey", "cartography", "gov", None, "Denver", "CO", False, 72000, 94000, 8,
     "Produce and revise US Topo quadrangle maps for the National Geospatial Program."),
    ("Geodesist", "NOAA National Geodetic Survey", "other", "gov", None, "Silver Spring", "MD", False, 90000, 120000, 20,
     "Maintain the National Spatial Reference System."),
    ("Remote Sensing Scientist", "Planet", "remote_sensing", "ats", "greenhouse", "San Francisco", "CA", False, 130000, 165000, 6,
     "Develop calibration/validation pipelines for daily satellite imagery."),
    ("Geospatial Data Engineer", "Regrid", "spatial_ds", "ats", "ashby", None, None, True, 110000, 140000, 9,
     "Build and scale the nationwide parcel data pipeline."),
    ("GIS Specialist", "City of Austin", "gis", "employer", None, "Austin", "TX", False, 62000, 78000, 15,
     "Maintain enterprise GIS layers for public works and emergency response."),
    ("GIS Technician", "Douglas County", "gis", "employer", None, "Castle Rock", "CO", False, 48000, 60000, 30,
     "Digitize as-built drawings and maintain the county cadastral fabric."),
    ("Photogrammetrist", "Woolpert", "surveying", "ats", "icims", "Dayton", "OH", False, 70000, 92000, 18,
     "Process aerial LiDAR and imagery for statewide orthophoto programs."),
    ("Land Surveyor in Training", "Bowman Consulting", "surveying", "ats", "workday", "Chantilly", "VA", False, 58000, 72000, 25,
     "Assist licensed surveyors with boundary, ALTA, and topographic surveys."),
    ("Spatial Data Scientist", "Zillow", "spatial_ds", "ats", "smartrecruiters", "Seattle", "WA", False, 140000, 175000, 3,
     "Model housing market dynamics with geospatial machine learning."),
    ("GIS Developer", "Trimble", "geo_dev", "ats", "workday", "Westminster", "CO", False, 95000, 125000, 11,
     "Develop positioning and mapping workflows for civil construction."),
    ("Cartographic Product Engineer", "Mapbox", "cartography", "ats", "greenhouse", None, None, True, 125000, 160000, 7,
     "Design and tune global basemap styles rendered billions of times a day."),
    ("Remote Sensing Analyst", "Maxar", "remote_sensing", "ats", "workday", "Longmont", "CO", False, 85000, 110000, 14,
     "Exploit electro-optical and SAR imagery for defense and intelligence."),
    ("GIS Program Manager", "ICF", "gis", "ats", "icims", "Reston", "VA", False, 105000, 135000, 22,
     "Lead geospatial delivery for federal environmental clients."),
    ("Geospatial Analyst", "National Park Service", "gis", "gov", None, "Fort Collins", "CO", False, 64000, 83000, 10,
     "Support natural resource monitoring with imagery and field GPS data."),
    ("Hydrographic Surveyor", "NOAA Office of Coast Survey", "surveying", "gov", None, "Norfolk", "VA", False, 78000, 101000, 27,
     "Acquire and process multibeam sonar data aboard NOAA vessels."),
    ("GIS Analyst II", "Duke Energy", "gis", "ats", "workday", "Charlotte", "NC", False, 70000, 88000, 16,
     "Maintain electric distribution network data in an Esri Utility Network."),
    ("Geospatial Software Engineer", "Felt", "geo_dev", "ats", "ashby", None, None, True, 150000, 185000, 5,
     "Build collaborative, browser-native mapping tools."),
    ("Earth Observation Data Scientist", "Pachama", "remote_sensing", "ats", "greenhouse", None, None, True, 135000, 160000, 13,
     "Quantify forest carbon with satellite imagery and ML."),
    ("Cartographer / Map Designer", "National Geographic Society", "cartography", "employer", None, "Washington", "DC", False, 68000, 85000, 21,
     "Create reference and thematic maps for editorial projects."),
    ("Survey CAD Technician", "Kimley-Horn", "surveying", "employer", None, "Phoenix", "AZ", False, 55000, 70000, 19,
     "Draft survey deliverables in Civil 3D from field data."),
    ("GIS Coordinator", "State of Montana DNRC", "gis", "gov", None, "Helena", "MT", False, 61000, 76000, 24,
     "Coordinate statewide hydrography and cadastral data stewardship."),
    ("Geospatial Data Analyst", "CARTO", "spatial_ds", "ats", "lever", None, None, True, 95000, 120000, 8,
     "Help customers solve spatial analytics problems on the CARTO platform."),
    ("Imagery Analyst", "BlackSky", "remote_sensing", "ats", "greenhouse", "Herndon", "VA", False, 80000, 105000, 17,
     "Monitor global activity with high-revisit satellite imagery."),
    ("GIS Web Developer", "Timmons Group", "geo_dev", "employer", None, "Richmond", "VA", False, 85000, 110000, 26,
     "Build custom geospatial web applications for state and local government."),
    ("Utility GIS Mapping Technician", "Xcel Energy", "gis", "ats", "workday", "Minneapolis", "MN", False, 52000, 66000, 29,
     "Map gas and electric assets from construction records."),
    ("LiDAR Production Analyst", "NV5 Geospatial", "remote_sensing", "employer", None, "Lexington", "KY", False, 50000, 64000, 23,
     "Classify point clouds and derive terrain products for USGS 3DEP."),
    ("Junior Spatial Data Engineer", "Overture Maps Foundation", "spatial_ds", "employer", None, None, None, True, 100000, 125000, 2,
     "Wrangle planet-scale open map data with Spark and DuckDB."),
    ("GIS Field Technician", "Davey Resource Group", "gis", "employer", None, "Atlanta", "GA", False, 45000, 56000, 31,
     "Inventory urban forestry assets with mobile GIS."),
    # --- the cautionary tales: aggregator-only, scam-pattern postings --------
    ("Work From Home GIS Data Entry", "GeoData Solutions LLC", "gis", "aggregator", None, None, None, True, None, None, 1,
     "Earn $400 per hour, no experience needed! Pay a small $50 registration fee "
     "to receive your starter kit, then message us on Telegram only to begin."),
    ("Mapping Assistant - Immediate Start", "QuickMap Partners", "other", "aggregator", None, "Miami", "FL", False, None, None, 2,
     "We will send a cashier's check to buy equipment before you start. Provide "
     "your bank account and SSN before the interview to speed up onboarding."),
]

ATS_URLS = {
    "lever": "https://jobs.lever.co/{co}/{n}",
    "greenhouse": "https://boards.greenhouse.io/{co}/jobs/{n}",
    "ashby": "https://jobs.ashbyhq.com/{co}/{n}",
    "workday": "https://{co}.wd5.myworkdayjobs.com/en-US/careers/job/{n}",
    "icims": "https://careers-{co}.icims.com/jobs/{n}/job",
    "smartrecruiters": "https://jobs.smartrecruiters.com/{co}/{n}",
}


def build_jobs() -> list[Job]:
    first_seen = datetime.now(timezone.utc).isoformat()
    jobs = []
    for n, row in enumerate(SAMPLES, start=1):
        (title, employer, category, source_type, ats, city, state, remote,
         smin, smax, posted, lead) = row
        slug = employer.lower().replace(" ", "").replace(".", "").replace("-", "")[:12]
        if ats:
            canonical = ATS_URLS[ats].format(co=slug, n=1000 + n)
            source = canonical
        elif source_type == "gov":
            canonical = f"https://www.usajobs.gov/job/{800000 + n}"
            source = canonical
        elif source_type == "employer":
            canonical = f"https://www.{slug}.com/careers/{1000 + n}"
            source = canonical
        else:  # aggregator-only: discovered, never traced
            canonical = None
            source = f"https://www.indeed.com/viewjob?jk=fix{n:04d}"

        description = lead if source_type == "aggregator" else lead + BOILERPLATE
        job = Job(
            id="pending",
            title=title,
            employer=employer,
            category=category,
            sourceUrl=source,
            canonicalUrl=canonical,
            sourceType=SourceType(source_type),
            atsVendor=ats,
            city=city,
            state=state,
            remote=remote,
            salaryMin=smin,
            salaryMax=smax,
            postedDate=days_ago(posted),
            firstSeen=first_seen,
            description=description,
            trustScore=0,
        )
        jobs.append(_enrich(job, first_seen))
    return jobs


def main() -> None:
    jobs = build_jobs()
    export(jobs, str(WEB_DATA / "jobs.json"), str(WEB_DATA / "meta.json"))
    states = len({j.state for j in jobs if j.state})
    print(f"wrote {len(jobs)} fixture jobs across {states} states -> {WEB_DATA}")


if __name__ == "__main__":
    main()
