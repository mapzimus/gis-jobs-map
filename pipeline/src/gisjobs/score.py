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

import re
from datetime import datetime, timedelta, timezone

from .config import FREE_EMAIL_DOMAINS
from .models import Job, SourceType, TrustReason

NEUTRAL_BASE = 50

# Layer 0 — source provenance
VERIFIED_SOURCE = 30
GOV_SOURCE = 25
CURATED_BOARD = 12
UNTRACEABLE = -20

# Layer 1 — domain & contact
NEW_DOMAIN_DAYS = 90
NEW_DOMAIN = -20
AGED_DOMAIN_DAYS = 730          # 2+ years earns the full bonus
AGED_DOMAIN = 10
MATURE_DOMAIN_DAYS = 365        # 1-2 years earns half
MATURE_DOMAIN = 5
FREE_EMAIL = -15

# Layer 2 — content
REDFLAG_EACH = -10
HAS_SALARY = 5
DETAILED = 3
DETAILED_MIN_CHARS = 300
RECENT = 3
RECENT_DAYS = 30

# Layer 3 — optional LLM verdict
LLM_SCAM = -25
LLM_CLEAR = 5

# Human labels for content red-flag codes the scrapers may emit. Unknown codes
# still score (and surface) — they just get a generic label.
REDFLAG_LABELS = {
    "upfront_fee": "Asks for an upfront fee",
    "buy_equipment": "Asks you to buy equipment",
    "wire_transfer": "Mentions wire transfers / pay-before-start",
    "pii_early": "Requests SSN/bank details before hiring",
    "offplatform_contact": "Telegram/WhatsApp-only contact",
    "unrealistic_pay": "Unrealistic pay for the role",
}


# Phrase patterns that produce the red-flag codes above. Conservative on
# purpose — a false "scam" label is worse than a miss (PLAN.md -> "Risks").
REDFLAG_PATTERNS: dict[str, re.Pattern] = {
    "upfront_fee": re.compile(
        r"\b(application|training|processing|registration|starter|admin)\s+fee\b"
        r"|\bpay\b[^.]{0,40}\bupfront\b",
        re.IGNORECASE,
    ),
    "buy_equipment": re.compile(
        r"\b(purchase|buy)\b[^.]{0,50}\b(equipment|software|laptop|materials)\b"
        r"|\bcheck\b[^.]{0,40}\bequipment\b",
        re.IGNORECASE,
    ),
    "wire_transfer": re.compile(
        r"\bwire\s+transfer\b|\bwestern\s+union\b|\bmoneygram\b|\bcashier'?s\s+check\b"
        r"|\bzelle\b|\bbitcoin\b|\bgift\s+cards?\b",
        re.IGNORECASE,
    ),
    "pii_early": re.compile(
        r"\b(ssn|social\s+security|bank\s+account|routing\s+number|driver'?s\s+licen[sc]e"
        r"|date\s+of\s+birth)\b[^.]{0,60}\b(before|prior\s+to|to\s+apply|application)\b",
        re.IGNORECASE,
    ),
    "offplatform_contact": re.compile(
        r"\b(telegram|whatsapp|google\s+chat|signal)\b[^.]{0,40}"
        r"\b(only|contact|interview|message|text)\b",
        re.IGNORECASE,
    ),
    "unrealistic_pay": re.compile(
        r"\$\s?[3-9]\d{2,}\s?(/|per\s+)(hour|hr)\b"
        r"|\bno\s+experience\b[^.]{0,60}\$\s?\d{3,}",
        re.IGNORECASE,
    ),
}


def detect_redflags(text: str) -> list[str]:
    """Scan posting text for scam phrasing -> red-flag codes for ``signals``."""
    return [code for code, pat in REDFLAG_PATTERNS.items() if pat.search(text or "")]


def _reason(code: str, label: str, weight: int) -> TrustReason:
    return TrustReason(
        code=code,
        label=label,
        polarity="pos" if weight >= 0 else "neg",
        weight=weight,
    )


def score_job(job: Job, signals: dict) -> tuple[int, list[TrustReason]]:
    """Compute ``(trust_score, trust_reasons)`` for a job.

    ``signals`` carries enrichment that isn't on the Job itself::

        {
            "domain_age_days": int | None,
            "contact_email": str | None,
            "redflags": list[str],     # e.g. ["upfront_fee", "wire_transfer"]
            "llm_scam": bool | None,   # optional Anthropic classifier verdict
        }

    Missing/None signals are neutral: they neither add nor subtract, so the
    scorer degrades gracefully when enrichment (WHOIS, LLM) is unavailable.
    """
    reasons: list[TrustReason] = []

    # --- Layer 0: provenance — the biggest factor ----------------------------
    if job.source_type == SourceType.GOV:
        reasons.append(_reason("gov_source", "Government posting (USAJOBS)", GOV_SOURCE))
    elif job.canonical_url and job.source_type in (SourceType.EMPLOYER, SourceType.ATS):
        reasons.append(
            _reason("verified_source", "Verified on employer site/ATS", VERIFIED_SOURCE)
        )
    elif job.canonical_url and job.source_type == SourceType.BOARD:
        # Curated remote boards (Remotive, Jobicy, ...) review listings before
        # publishing — real provenance, though weaker than the employer's own
        # ATS. Without this branch every remote-board job would score as if it
        # had no source at all.
        reasons.append(
            _reason("curated_board", "Listed on a curated job board", CURATED_BOARD)
        )
    elif job.canonical_url is None:
        reasons.append(
            _reason("untraceable", "No canonical employer source found", UNTRACEABLE)
        )

    # --- Layer 1: domain age + contact email ----------------------------------
    age = signals.get("domain_age_days")
    if age is not None:
        if age < NEW_DOMAIN_DAYS:
            reasons.append(
                _reason("new_domain", f"Domain registered <{NEW_DOMAIN_DAYS} days ago", NEW_DOMAIN)
            )
        elif age >= AGED_DOMAIN_DAYS:
            reasons.append(_reason("aged_domain", "Long-established domain", AGED_DOMAIN))
        elif age >= MATURE_DOMAIN_DAYS:
            reasons.append(_reason("aged_domain", "Domain over a year old", MATURE_DOMAIN))

    email = signals.get("contact_email")
    if email and "@" in email:
        domain = email.rsplit("@", 1)[1].lower()
        if domain in FREE_EMAIL_DOMAINS:
            reasons.append(
                _reason("free_email_contact", "Contact uses a free email provider", FREE_EMAIL)
            )

    # --- Layer 2: content signals ---------------------------------------------
    for flag in signals.get("redflags") or []:
        label = REDFLAG_LABELS.get(flag, f"Red-flag phrase: {flag}")
        reasons.append(_reason(f"redflag_{flag}", label, REDFLAG_EACH))

    if job.salary_min is not None or job.salary_max is not None:
        reasons.append(_reason("has_salary", "Structured salary listed", HAS_SALARY))

    if len(job.description) >= DETAILED_MIN_CHARS:
        reasons.append(_reason("detailed", "Substantive job description", DETAILED))

    if _posted_recently(job.posted_date):
        reasons.append(_reason("recent", f"Posted within {RECENT_DAYS} days", RECENT))

    # --- Layer 3: optional LLM verdict -----------------------------------------
    llm_scam = signals.get("llm_scam")
    if llm_scam is True:
        reasons.append(_reason("llm_flag", "AI classifier flagged scam patterns", LLM_SCAM))
    elif llm_scam is False:
        reasons.append(_reason("llm_clear", "AI classifier found no scam patterns", LLM_CLEAR))

    score = NEUTRAL_BASE + sum(r.weight for r in reasons)
    return max(0, min(100, score)), reasons


def _posted_recently(posted_date: str | None) -> bool:
    if not posted_date:
        return False
    try:
        posted = datetime.fromisoformat(posted_date.replace("Z", "+00:00"))
    except ValueError:
        return False
    if posted.tzinfo is None:
        posted = posted.replace(tzinfo=timezone.utc)
    return datetime.now(timezone.utc) - posted <= timedelta(days=RECENT_DAYS)
