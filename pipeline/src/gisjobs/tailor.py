"""Resume tailoring: R1-R4 variant recommendation + honest per-job briefs.

Max maintains four lane-tuned resume variants (documented in
docs/search-profile.md). This module maps a job onto the right variant and
writes a tailoring brief that ALWAYS carries the accuracy guardrails from his
career-ground-truth notes — the whole point of that system is that materials
never drift beyond the evidence, so the guardrails travel with every brief.
"""

from __future__ import annotations

import re
from pathlib import Path

from .models import Category, Job, SourceType

VARIANTS = {
    "R1": "Municipal / Public-Sector GIS — ArcGIS, municipal projects, "
          "emergency planning, stakeholder communication",
    "R2": "GIS Engineering / Consulting — PostGIS, Python/arcpy, R, "
          "client-facing delivery, shipped products",
    "R3": "Data Analyst / Business Analyst — SQL/R/Python, applied "
          "statistics, dashboards, operational analytics",
    "R4": "AI / Full-Stack / FDE — howe2math, TappyMaps, APIs, migrations, "
          "validation harnesses, AI-assisted workflows",
}

# The "never claim" list from the vault's career-ground-truth page. These are
# quoted in every brief on purpose: tailoring pressure is exactly when
# embellishment creeps in.
GUARDRAILS = [
    "No GIS experience before 2023 (the master's program) — never imply otherwise.",
    "M.S. GPA is 3.44 (transcript), not 3.5 — use 3.44 anywhere precision matters.",
    "Lynn attendance analysis: ~2,048 single-year records, not 10,000+.",
    "Salem Food Pantry was a team of three, not solo work.",
    "MA EV charging siting was a research PROPOSAL — never claim an executed MCDA.",
    "Red Cross: Jan 2012 - May 2013 disaster-planning internship, not full-time GIS.",
    "Claim unsupervised classification confidently; do NOT claim supervised-"
    "classification proficiency.",
    "No FAA Part 107, no security clearance, no USGIF certification, no GRA role.",
    "Claimable: MTEL Math 63 passed (provisional MA math license, 2026); "
    "10 FEMA ICS certifications.",
]

_MUNICIPAL_RE = re.compile(
    r"\b(town of|city of|county|commonwealth of|state of|regional planning|"
    r"planning commission|council of governments|metropolitan planning|"
    r"transit authority|water authority|public schools)\b",
    re.IGNORECASE,
)


def recommend_variant(job: Job) -> tuple[str, str]:
    """Map a job to the resume variant to start from, with the reasoning."""
    public_sector = bool(
        job.source_type == SourceType.GOV
        or (job.employer and _MUNICIPAL_RE.search(job.employer))
    )
    cat = job.category

    if cat == Category.AI_SOFTWARE:
        return "R4", "AI / LLM / SaaS / full-stack title — lead with howe2math, TappyMaps, LLM work"
    if cat in (Category.DATA_ANALYTICS, Category.SPATIAL_DS):
        return "R3", "Data/analytics title — lead with SQL/R/Python + applied stats"
    if cat == Category.GEO_DEV:
        return "R4", "Geospatial engineering title — lead with shipped products + APIs"
    if cat == Category.PLANNING_ENV:
        if public_sector:
            return "R1", "Planning role at a public-sector employer — municipal framing"
        return "R2", "Planning/environmental role at a firm — consulting framing"
    # Core geo categories (GIS, remote sensing, cartography, surveying, other)
    if public_sector:
        return "R1", "Public-sector geospatial role — municipal framing"
    return "R2", "Industry geospatial role — engineering/consulting framing"


def build_brief(job: Job) -> str:
    """Render the tailoring brief markdown for one job."""
    variant, reason = recommend_variant(job)
    salary = ""
    if job.salary_min or job.salary_max:
        lo = f"${job.salary_min:,}" if job.salary_min else "?"
        hi = f"${job.salary_max:,}" if job.salary_max else "?"
        salary = f"\n- **Salary**: {lo} – {hi}"
    where = job.location_label or ", ".join(p for p in (job.city, job.state) if p) \
        or ("Remote" if job.remote else "Unknown")

    trust_notes = "\n".join(
        f"  - {'+' if r.polarity == 'pos' else '−'} {r.label}" for r in job.trust_reasons
    )
    worth_notes = "\n".join(
        f"  - {'+' if r.polarity == 'pos' else '−'} {r.label}" for r in job.worth_reasons
    )
    guardrails = "\n".join(f"- {g}" for g in GUARDRAILS)

    return f"""# Tailoring brief — {job.title} @ {job.employer}

- **Apply at**: {job.canonical_url or job.source_url}
- **Where**: {where}{" · remote" if job.remote else ""}
- **Category / lane**: {job.category.value}
- **Employment type**: {job.employment_type or "unspecified"}{salary}
- **Trust {job.trust_score}/100**
{trust_notes}
- **Worth {job.worth_score}/100**
{worth_notes}

## Start from resume {variant}

{VARIANTS[variant]}

Why: {reason}.

## Tailoring checklist

1. Mirror the posting's exact title phrase in the resume headline if honest
   (e.g. "GIS Analyst" over "Geospatial Professional").
2. Pull the top 3 hard requirements from the description below and make sure
   each is answered by a real bullet — reorder, don't invent.
3. Cover letter: direct, skill-forward voice. No AI-sounding filler.
4. Keep claims inside the guardrails. When in doubt, understate.

## Accuracy guardrails (non-negotiable)

{guardrails}

## Posting text (for requirement mining)

{job.description[:4000] or "(no description captured)"}
"""


def write_brief(job: Job, out_dir: str = "data/tailor") -> Path:
    slug = re.sub(r"[^a-z0-9]+", "-", job.title.lower()).strip("-")[:40]
    path = Path(out_dir) / f"{job.id}-{slug}.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(build_brief(job), encoding="utf-8")
    return path
