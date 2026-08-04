"""Tests for the worth-ranked apply queue + application persistence.

(The 7-day sprint scheduler was removed 2026-08-02 at Max's request — the
queue is now simply every eligible job, strongest first.)
"""

from __future__ import annotations

from gisjobs.apply import (
    build_queue,
    export_queue,
    load_applications,
    mark,
    merge_applications,
    queue_summary,
)
from gisjobs.models import ApplyStatus, Category, Job, SourceType


def _job(i: int, worth: int = 80, trust: int = 75, **overrides) -> Job:
    base = dict(
        id=f"job{i:02d}",
        title=f"GIS Analyst {i}",
        employer=f"Org {i}",
        category=Category.GIS,
        sourceUrl=f"https://example.com/{i}",
        canonicalUrl=f"https://boards.greenhouse.io/org/jobs/{i}",
        sourceType=SourceType.ATS,
        state="MA",
        remote=False,
        firstSeen="2026-08-01T00:00:00Z",
        trustScore=trust,
        worthScore=worth,
    )
    base.update(overrides)
    return Job(**base)


def test_build_queue_ranks_by_worth_and_persists(tmp_path):
    apps_path = str(tmp_path / "applications.json")
    jobs = [_job(i, worth=90 - i) for i in range(1, 12)]  # 11 eligible
    queued = build_queue(jobs, cap=7, apps_path=apps_path)

    assert len(queued) == 7
    worths = [j.worth_score for j in queued]
    assert worths == sorted(worths, reverse=True), "strongest first"
    assert all(j.apply_status == ApplyStatus.QUEUED for j in queued)

    apps = load_applications(apps_path)
    assert len(apps) == 7
    assert apps["job01"]["status"] == "queued"


def test_build_queue_filters_low_trust_and_worth(tmp_path):
    apps_path = str(tmp_path / "applications.json")
    jobs = [
        _job(1, worth=90),
        _job(2, worth=30),           # below MIN_WORTH_FOR_QUEUE (40)
        _job(3, worth=90, trust=20),  # below MIN_TRUST_FOR_QUEUE (45)
    ]
    queued = build_queue(jobs, apps_path=apps_path)
    assert [j.id for j in queued] == ["job01"]


def test_mark_applied_and_merge(tmp_path):
    apps_path = str(tmp_path / "applications.json")
    jobs = [_job(1), _job(2)]
    build_queue(jobs, cap=2, apps_path=apps_path)

    mark("job01", ApplyStatus.APPLIED, notes="sent resume", apps_path=apps_path)
    apps = load_applications(apps_path)
    merged = merge_applications(jobs, apps)

    by_id = {j.id: j for j in merged}
    assert by_id["job01"].apply_status == ApplyStatus.APPLIED
    assert by_id["job01"].notes == "sent resume"
    assert by_id["job01"].applied_at is not None
    assert by_id["job02"].apply_status == ApplyStatus.QUEUED


def test_build_queue_skips_terminal_statuses(tmp_path):
    apps_path = str(tmp_path / "applications.json")
    mark("job01", ApplyStatus.APPLIED, apps_path=apps_path)
    mark("job02", ApplyStatus.SKIPPED, apps_path=apps_path)
    jobs = [_job(1, worth=99), _job(2, worth=98), _job(3, worth=97)]
    queued = build_queue(jobs, cap=3, apps_path=apps_path)
    assert [j.id for j in queued] == ["job03"]


def test_export_queue_and_summary(tmp_path):
    jobs = [
        _job(1, worth=90).model_copy(update={"apply_status": ApplyStatus.QUEUED}),
        _job(2, worth=80).model_copy(update={"apply_status": ApplyStatus.APPLIED}),
    ]
    summary = queue_summary(jobs)
    assert summary["counts"]["queued"] == 1
    assert summary["counts"]["applied"] == 1

    path = tmp_path / "queue.json"
    exported = export_queue(jobs, str(path))
    assert path.exists()
    assert exported["queued"] == 1
    assert len(exported["jobs"]) == 2
    # Queued rows sort before non-queued regardless of worth.
    assert exported["jobs"][0]["id"] == "job01"


def test_export_queue_recommends_resume_variants(tmp_path):
    """Every queue row names the R1-R4 variant to start from."""
    jobs = [
        _job(1, category=Category.DATA_ANALYTICS),
        _job(2, employer="Town of Salem", category=Category.GIS),
        _job(3, category=Category.GEO_DEV),
    ]
    exported = export_queue(jobs, str(tmp_path / "queue.json"))
    variants = {r["id"]: r["resumeVariant"] for r in exported["jobs"]}
    assert variants["job01"] == "R3"
    assert variants["job02"] == "R1"
    assert variants["job03"] == "R4"
