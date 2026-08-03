"""Tests for New England + remote geographic scope filtering."""

from __future__ import annotations

from gisjobs.models import Job, SourceType
from gisjobs.scope import filter_scope, in_scope


def _job(**overrides) -> Job:
    base = dict(
        id="t1",
        title="GIS Analyst",
        employer="Acme",
        sourceUrl="https://example.com/j",
        sourceType=SourceType.ATS,
        firstSeen="2026-08-01T00:00:00Z",
        trustScore=70,
    )
    base.update(overrides)
    return Job(**base)


def test_new_england_onsite_in_scope():
    assert in_scope(_job(state="MA", remote=False))
    assert in_scope(_job(state="VT", remote=False))


def test_remote_anywhere_in_scope():
    assert in_scope(_job(state=None, remote=True))
    assert in_scope(_job(state="CA", remote=True))  # remote intl/US ok
    assert in_scope(_job(state="MA", remote=True))


def test_out_of_region_onsite_out_of_scope():
    assert not in_scope(_job(state="CA", remote=False))
    assert not in_scope(_job(state="DC", remote=False))
    assert not in_scope(_job(state=None, remote=False))


def test_filter_scope_keeps_ne_and_remote():
    jobs = [
        _job(id="1", state="MA", remote=False),
        _job(id="2", state="CO", remote=False),
        _job(id="3", state=None, remote=True),
        _job(id="4", state="TX", remote=True),
    ]
    kept = filter_scope(jobs)
    assert {j.id for j in kept} == {"1", "3", "4"}


# --- Country guard: international remote wanted, international on-site not ----

def test_international_remote_is_in_scope():
    """A Helsinki employer hiring remote is workable from Salem MA."""
    assert in_scope(_job(state=None, country="FI", remote=True))


def test_international_onsite_is_out_of_scope():
    """Max cannot relocate — on-site abroad never qualifies."""
    assert not in_scope(_job(state=None, country="FI", remote=False))
    assert not in_scope(_job(state=None, country="GB", remote=False))


def test_us_country_code_keeps_ne_behavior():
    assert in_scope(_job(state="MA", country="US", remote=False))
    assert not in_scope(_job(state="TX", country="US", remote=False))
