"""Normalize a posting's location text -> {state, lat, lng, remote}.

Detect remote/hybrid; geocode real addresses with the free U.S. Census Geocoder
(``geocoding.geo.census.gov``, ``benchmark=Public_AR_Current``); fall back to a
"City, ST" parse + state centroid. Cache results to save calls.
See PLAN.md -> "Risks" (vague locations) and Phase B.

The parsing parts are PURE LOGIC — build them test-first.
"""

from __future__ import annotations


def normalize_location(text: str) -> dict:
    """Map free-text location to a structured dict.

    Returns ``{"state": str | None, "lat": float | None,
    "lng": float | None, "remote": bool}``.

    Examples (see tests):
      "Boston, MA"          -> {"state": "MA", "lat": ..., "lng": ..., "remote": False}
      "Remote"              -> {"state": None, "lat": None, "lng": None, "remote": True}
      "Greater Boston Area" -> {"state": "MA", ...}
    """
    raise NotImplementedError("Build on brontosaurus — see PLAN.md, Phase B.")
