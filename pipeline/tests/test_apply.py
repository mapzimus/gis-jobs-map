"""Tests for the 7-day apply sprint planner + application persistence."""

from __future__ import annotations

from gisjobs.apply import (
    export_queue,
    load_applications,
    mark,
    merge_applications,
    plan_sprint,
    sprint_summary,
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


def test_plan_sprint_assigns_days_and_persists(tmp_path):
    apps_path = str(tmp_path / "applications.json")
    jobs = [_job(i, worth=90 - i) for i in range(1, 12)]  # 11 eligible
    queued = plan_sprint(jobs, days=7, per_day=1, apps_path=apps_path)

    assert len(queued) == 7  # 7 days × 1/day
    days = [j.sprint_day for j in queued]
    assert days == list(range(1, 8))
    assert all(j.apply_status == ApplyStatus.QUEUED for j in queued)

    apps = load_applications(apps_path)
    assert len(apps) == 7
    assert apps["job01"]["sprintDay"] == 1
    assert apps["job01"]["status"] == "queued"


def test_mark_applied_and_merge(tmp_path):
    apps_path = str(tmp_path / "applications.json")
    jobs = [_job(1), _job(2)]
    plan_sprint(jobs, days=2, per_day=1, apps_path=apps_path)

    mark("job01", ApplyStatus.APPLIED, notes="sent resume", apps_path=apps_path)
    apps = load_applications(apps_path)
    merged = merge_applications(jobs, apps)

    by_id = {j.id: j for j in merged}
    assert by_id["job01"].apply_status == ApplyStatus.APPLIED
    assert by_id["job01"].notes == "sent resume"
    assert by_id["job01"].applied_at is not None
    assert by_id["job02"].apply_status == ApplyStatus.QUEUED


def test_plan_skips_terminal_statuses(tmp_path):
    apps_path = str(tmp_path / "applications.json")
    mark("job01", ApplyStatus.APPLIED, apps_path=apps_path)
    mark("job02", ApplyStatus.SKIPPED, apps_path=apps_path)
    jobs = [_job(1, worth=99), _job(2, worth=98), _job(3, worth=97)]
    queued = plan_sprint(jobs, days=3, per_day=1, apps_path=apps_path)
    assert [j.id for j in queued] == ["job03"]


def test_export_queue_and_summary(tmp_path):
    jobs = [
        _job(1, worth=90).model_copy(update={
            "apply_status": ApplyStatus.QUEUED, "sprint_day": 1,
        }),
        _job(2, worth=80).model_copy(update={
            "apply_status": ApplyStatus.APPLIED, "sprint_day": 1,
        }),
    ]
    summary = sprint_summary(jobs, days=7)
    assert summary["counts"]["queued"] == 1
    assert summary["counts"]["applied"] == 1
    assert len(summary["byDay"]["1"]) == 2

    path = tmp_path / "queue.json"
    exported = export_queue(jobs, str(path), days=7)
    assert path.exists()
    assert exported["queued"] == 1
    assert len(exported["jobs"]) == 2
