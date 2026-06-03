"""Transparent trust scoring: signals -> (0-100 score, [TrustReason]).

This is the heart of the anti-scam feature and the most opinionated module in
the project, so it gets the most care (and tests). Layers (see PLAN.md ->
"Trust / scam scoring"):

  Layer 0  source verified to employer/ATS ......... big positive
  Layer 0  government (USAJOBS) .................... positive
  Layer 0  aggregator-only / untraceable .......... negative
  Layer 1  domain age (WHOIS/RDAP) ................ +older / -new (<90d)
  Layer 1  free-email contact ..................... negative
  Layer 2  content red-flags (fees, PII, off-platform contact, ...) negative
  Layer 2  has salary / detailed / recent ......... small positive
  Layer 3  optional Anthropic LLM classifier ...... adjusts + adds reason

Start at a neutral 50 and clamp to [0, 100]. Every adjustment MUST append a
TrustReason so the score is always explainable in the UI.
"""

from __future__ import annotations

from .models import Job, TrustReason

NEUTRAL_BASE = 50


def score_job(job: Job, signals: dict) -> tuple[int, list[TrustReason]]:
    """Compute ``(trust_score, trust_reasons)`` for a job.

    ``signals`` carries enrichment that isn't on the Job itself, e.g.::

        {
            "domain_age_days": int | None,
            "contact_email": str | None,
            "redflags": list[str],     # e.g. ["upfront_fee", "wire_transfer"]
            "llm_scam": bool | None,   # optional Anthropic classifier verdict
        }

    NOTE (this is the meaningful-decision module): the exact weights and how the
    signals combine is a real design choice. Implement it test-first — a starter
    test lives in ``tests/test_score.py``. The behavior the tests pin down
    matters more than the specific numbers.
    """
    raise NotImplementedError("Implement me first, TDD — see tests/test_score.py.")
