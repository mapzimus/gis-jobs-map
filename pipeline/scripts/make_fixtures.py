"""Generate fixture jobs.json/meta.json/queue.json for local UI development.

Personal scope: New England on-site + remote (anywhere). Every record passes
through the real enrichment path (geocode -> redflag -> trust -> worth -> id)
and the real exporter. Run from pipeline/:

    uv run python scripts/make_fixtures.py
    uv run gisjobs sprint --days 7 --per-day 4
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

from gisjobs import apply as apply_mod
from gisjobs.export import export
from gisjobs.models import Job, SourceType
from gisjobs.pipeline import _enrich
from gisjobs.scope import filter_scope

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


# Personal hunt fixtures: New England + remote (+ a few out-of-scope to prove filter).
# (title, employer, category, source_type, ats, city, state, remote,
#  salary_min, salary_max, posted_days_ago, description_lead)
SAMPLES = [
    # --- New England on-site / hybrid ---------------------------------------
    ("GIS Analyst", "MassDOT", "gis", "gov", None, "Boston", "MA", False, 72000, 92000, 3,
     "Support statewide transportation GIS layers and linear referencing."),
    ("GIS Specialist", "City of Cambridge", "gis", "employer", None, "Cambridge", "MA", False, 68000, 86000, 6,
     "Maintain enterprise GIS for planning, DPW, and emergency response."),
    ("Geospatial Developer", "Harvard University", "geo_dev", "ats", "workday", "Cambridge", "MA", False, 95000, 125000, 8,
     "Build campus mapping tools and research spatial data pipelines."),
    ("Cartographer", "Appalachian Mountain Club", "cartography", "employer", None, "Boston", "MA", False, 62000, 78000, 12,
     "Design trail and recreation maps for the White Mountains."),
    ("GIS Coordinator", "State of Vermont ANR", "gis", "gov", None, "Montpelier", "VT", False, 70000, 88000, 10,
     "Coordinate natural resource GIS across Vermont agencies."),
    ("Land Surveyor", "VHB", "surveying", "ats", "workday", "Watertown", "MA", False, 75000, 98000, 15,
     "Boundary and topographic surveys for New England infrastructure."),
    ("GIS Analyst II", "Eversource", "gis", "ats", "workday", "Berlin", "CT", False, 78000, 100000, 7,
     "Maintain electric distribution network data in Esri Utility Network."),
    ("Spatial Data Analyst", "Brown University", "spatial_ds", "ats", "workday", "Providence", "RI", False, 80000, 105000, 9,
     "Support research GIS and campus planning analytics."),
    ("GIS Technician", "City of Portland", "gis", "employer", None, "Portland", "ME", False, 52000, 64000, 18,
     "Digitize as-builts and maintain the city cadastral fabric."),
    ("Remote Sensing Analyst", "University of New Hampshire", "remote_sensing", "employer", None, "Durham", "NH", False, 70000, 90000, 11,
     "Process coastal LiDAR and imagery for New Hampshire Sea Grant."),
    ("GIS Planner", "Town of Burlington", "gis", "employer", None, "Burlington", "VT", False, 60000, 76000, 14,
     "Planning board GIS support and zoning map maintenance."),
    ("Geospatial Data Engineer", "MIT Lincoln Laboratory", "spatial_ds", "ats", "workday", "Lexington", "MA", False, 120000, 155000, 5,
     "Build secure geospatial pipelines for research programs."),
    # --- Remote (US + international-friendly) -------------------------------
    ("Geospatial Software Engineer", "Felt", "geo_dev", "ats", "ashby", None, None, True, 150000, 185000, 4,
     "Build collaborative, browser-native mapping tools. Fully remote."),
    ("Cartographic Product Engineer", "Mapbox", "cartography", "ats", "greenhouse", None, None, True, 125000, 160000, 6,
     "Design and tune global basemap styles. Remote-friendly."),
    ("Geospatial Data Engineer", "Regrid", "spatial_ds", "ats", "ashby", None, None, True, 110000, 140000, 8,
     "Scale the nationwide parcel data pipeline. Remote US."),
    ("Earth Observation Data Scientist", "Pachama", "remote_sensing", "ats", "greenhouse", None, None, True, 135000, 160000, 5,
     "Quantify forest carbon with satellite imagery and ML. Remote."),
    ("Junior Spatial Data Engineer", "Overture Maps Foundation", "spatial_ds", "employer", None, None, None, True, 100000, 125000, 2,
     "Wrangle planet-scale open map data with Spark and DuckDB. Remote."),
    ("Geospatial Data Analyst", "CARTO", "spatial_ds", "ats", "lever", None, None, True, 95000, 120000, 7,
     "Help customers solve spatial analytics on CARTO. Remote (intl OK)."),
    ("GIS Developer", "DevResults", "geo_dev", "ats", "greenhouse", None, None, True, 90000, 120000, 9,
     "International development GIS platform. Remote worldwide."),
    ("Remote Sensing Scientist", "Planet", "remote_sensing", "ats", "greenhouse", None, None, True, 130000, 165000, 3,
     "Calibration/validation pipelines for daily satellite imagery. Remote."),
    ("Spatial Data Scientist", "Radiant Earth", "spatial_ds", "ats", "lever", None, None, True, 115000, 145000, 10,
     "Open ML for Earth observation. Remote-first nonprofit."),
    ("GIS Specialist", "Humanitarian OpenStreetMap Team", "gis", "employer", None, None, None, True, 65000, 85000, 13,
     "Support disaster mapping activations. Remote international."),
    # --- Out of scope (should be filtered) ----------------------------------
    ("GIS Analyst", "Esri", "gis", "ats", "lever", "Redlands", "CA", False, 75000, 95000, 4,
     "Support the ArcGIS Living Atlas team in Redlands (on-site)."),
    ("GIS Technician", "Douglas County", "gis", "employer", None, "Castle Rock", "CO", False, 48000, 60000, 30,
     "On-site Colorado county GIS role."),
    # --- Scam-pattern remote (in scope geographically, low trust/worth) -----
    ("Work From Home GIS Data Entry", "GeoData Solutions LLC", "gis", "aggregator", None, None, None, True, None, None, 1,
     "Earn $45/hr from home! Pay a small training fee to get started. "
     "Contact us on Telegram only to apply. Wire transfer for equipment."),
    ("Remote Mapping Specialist — Immediate Hire", "Atlas Pros Inc", "gis", "aggregator", None, None, None, True, None, None, 2,
     "No experience needed, $300/hour. Buy our starter software kit. "
     "Message WhatsApp only. Send bank details before interview."),
]


def build() -> list[Job]:
    now = datetime.now(timezone.utc).isoformat()
    jobs: list[Job] = []
    for i, row in enumerate(SAMPLES):
        (title, employer, category, source_type, ats, city, state, remote,
         sal_min, sal_max, posted, lead) = row
        source = SourceType(source_type)
        if source == SourceType.ATS and ats:
            canonical = f"https://boards.greenhouse.io/{employer.lower().replace(' ', '')}/jobs/{1000 + i}"
            if ats == "lever":
                canonical = f"https://jobs.lever.co/{employer.lower().replace(' ', '')}/{1000 + i}"
            elif ats == "ashby":
                canonical = f"https://jobs.ashbyhq.com/{employer.lower().replace(' ', '')}/{1000 + i}"
            elif ats == "workday":
                canonical = f"https://{employer.lower().replace(' ', '')}.myworkdayjobs.com/en-US/{1000 + i}"
            source_url = canonical
        elif source == SourceType.GOV:
            canonical = f"https://www.usajobs.gov/job/{500000 + i}"
            source_url = canonical
        elif source == SourceType.EMPLOYER:
            slug = employer.lower().replace(" ", "")
            canonical = f"https://careers.{slug}.org/jobs/{1000 + i}"
            source_url = canonical
        else:
            canonical = None
            source_url = f"https://www.indeed.com/viewjob?jk=fake{i}"

        partial = Job(
            id="pending",
            title=title,
            employer=employer,
            category=category,  # type: ignore[arg-type]
            sourceUrl=source_url,
            canonicalUrl=canonical,
            sourceType=source,
            atsVendor=ats,
            city=city,
            state=state,
            remote=remote,
            salaryMin=sal_min,
            salaryMax=sal_max,
            postedDate=days_ago(posted),
            firstSeen=now,
            description=lead + BOILERPLATE,
            trustScore=0,
        )
        jobs.append(_enrich(partial, now))
    return jobs


def main() -> None:
    jobs = filter_scope(build())
    jobs_path = WEB_DATA / "jobs.json"
    meta_path = WEB_DATA / "meta.json"
    queue_path = WEB_DATA / "queue.json"
    apps_path = Path(__file__).resolve().parents[1] / "data" / "applications.json"

    export(jobs, str(jobs_path), str(meta_path))
    # Seed a 7-day sprint so the Sprint view has something to show.
    if apps_path.exists():
        apps_path.unlink()
    apply_mod.plan_sprint(jobs, days=7, per_day=4, apps_path=str(apps_path))
    apps = apply_mod.load_applications(str(apps_path))
    jobs = apply_mod.merge_applications(jobs, apps)
    export(jobs, str(jobs_path), str(meta_path))
    apply_mod.export_queue(jobs, str(queue_path), days=7)
    print(f"Wrote {len(jobs)} in-scope jobs -> {jobs_path}")
    print(f"Queue -> {queue_path}")


if __name__ == "__main__":
    main()
