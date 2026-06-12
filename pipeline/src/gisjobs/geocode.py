"""Normalize a posting's location text -> {state, lat, lng, remote}.

Detect remote/hybrid; parse "City, ST" / "City, Full State" / metro-area
phrasings with built-in lookup tables (major-city coords, state centroids);
optionally geocode full street addresses with the free U.S. Census Geocoder
(``geocoding.geo.census.gov``, no key needed). Vague-but-stateable locations
fall back to the state centroid so they still land on the map.
See PLAN.md -> "Risks" (vague locations) and Phase B.

``normalize_location`` is PURE LOGIC (no network) — see tests/test_geocode.py.
``census_geocode`` is the only function that touches the network, and caches.
"""

from __future__ import annotations

import re
from functools import lru_cache

import httpx

# --- Reference data -----------------------------------------------------------

STATE_NAMES: dict[str, str] = {
    "alabama": "AL", "alaska": "AK", "arizona": "AZ", "arkansas": "AR",
    "california": "CA", "colorado": "CO", "connecticut": "CT", "delaware": "DE",
    "district of columbia": "DC", "florida": "FL", "georgia": "GA", "hawaii": "HI",
    "idaho": "ID", "illinois": "IL", "indiana": "IN", "iowa": "IA",
    "kansas": "KS", "kentucky": "KY", "louisiana": "LA", "maine": "ME",
    "maryland": "MD", "massachusetts": "MA", "michigan": "MI", "minnesota": "MN",
    "mississippi": "MS", "missouri": "MO", "montana": "MT", "nebraska": "NE",
    "nevada": "NV", "new hampshire": "NH", "new jersey": "NJ", "new mexico": "NM",
    "new york": "NY", "north carolina": "NC", "north dakota": "ND", "ohio": "OH",
    "oklahoma": "OK", "oregon": "OR", "pennsylvania": "PA", "rhode island": "RI",
    "south carolina": "SC", "south dakota": "SD", "tennessee": "TN", "texas": "TX",
    "utah": "UT", "vermont": "VT", "virginia": "VA", "washington": "WA",
    "west virginia": "WV", "wisconsin": "WI", "wyoming": "WY",
}

# Approximate interior centroids — the "vague location" fallback pin.
STATE_CENTROIDS: dict[str, tuple[float, float]] = {
    "AL": (32.78, -86.83), "AK": (64.07, -152.28), "AZ": (34.27, -111.66),
    "AR": (34.89, -92.44), "CA": (37.18, -119.47), "CO": (39.00, -105.55),
    "CT": (41.62, -72.73), "DE": (38.99, -75.51), "DC": (38.91, -77.01),
    "FL": (28.63, -82.45), "GA": (32.64, -83.44), "HI": (20.29, -156.37),
    "ID": (44.35, -114.61), "IL": (40.04, -89.20), "IN": (39.89, -86.28),
    "IA": (42.08, -93.50), "KS": (38.49, -98.38), "KY": (37.53, -85.30),
    "LA": (31.07, -92.00), "ME": (45.37, -69.24), "MD": (39.06, -76.79),
    "MA": (42.26, -71.81), "MI": (44.35, -85.41), "MN": (46.28, -94.31),
    "MS": (32.74, -89.67), "MO": (38.36, -92.46), "MT": (47.05, -109.63),
    "NE": (41.54, -99.80), "NV": (39.33, -116.63), "NH": (43.68, -71.58),
    "NJ": (40.19, -74.67), "NM": (34.41, -106.11), "NY": (42.95, -75.53),
    "NC": (35.56, -79.39), "ND": (47.45, -100.47), "OH": (40.29, -82.79),
    "OK": (35.59, -97.49), "OR": (43.93, -120.56), "PA": (40.88, -77.80),
    "RI": (41.68, -71.56), "SC": (33.92, -80.90), "SD": (44.44, -100.23),
    "TN": (35.86, -86.35), "TX": (31.48, -99.33), "UT": (39.31, -111.67),
    "VT": (44.07, -72.67), "VA": (37.52, -78.85), "WA": (47.38, -120.45),
    "WV": (38.64, -80.62), "WI": (44.62, -89.99), "WY": (43.00, -107.55),
}

# (city, state) -> coords for precise pins on common job-market metros.
# Includes GIS-industry towns (e.g. Redlands = Esri HQ) beyond the usual list.
MAJOR_CITIES: dict[tuple[str, str], tuple[float, float]] = {
    ("new york", "NY"): (40.7128, -74.0060), ("buffalo", "NY"): (42.8864, -78.8784),
    ("los angeles", "CA"): (34.0522, -118.2437), ("san francisco", "CA"): (37.7749, -122.4194),
    ("san diego", "CA"): (32.7157, -117.1611), ("san jose", "CA"): (37.3382, -121.8863),
    ("sacramento", "CA"): (38.5816, -121.4944), ("redlands", "CA"): (34.0556, -117.1825),
    ("chicago", "IL"): (41.8781, -87.6298),
    ("houston", "TX"): (29.7604, -95.3698), ("dallas", "TX"): (32.7767, -96.7970),
    ("austin", "TX"): (30.2672, -97.7431), ("san antonio", "TX"): (29.4241, -98.4936),
    ("fort worth", "TX"): (32.7555, -97.3308), ("el paso", "TX"): (31.7619, -106.4850),
    ("phoenix", "AZ"): (33.4484, -112.0740), ("tucson", "AZ"): (32.2226, -110.9747),
    ("philadelphia", "PA"): (39.9526, -75.1652), ("pittsburgh", "PA"): (40.4406, -79.9959),
    ("seattle", "WA"): (47.6062, -122.3321), ("spokane", "WA"): (47.6588, -117.4260),
    ("denver", "CO"): (39.7392, -104.9903), ("colorado springs", "CO"): (38.8339, -104.8214),
    ("fort collins", "CO"): (40.5853, -105.0844), ("boulder", "CO"): (40.0150, -105.2705),
    ("boston", "MA"): (42.3601, -71.0589),
    ("washington", "DC"): (38.9072, -77.0369),
    ("arlington", "VA"): (38.8816, -77.0910), ("alexandria", "VA"): (38.8048, -77.0469),
    ("richmond", "VA"): (37.5407, -77.4360), ("chantilly", "VA"): (38.8943, -77.4311),
    ("atlanta", "GA"): (33.7490, -84.3880), ("savannah", "GA"): (32.0809, -81.0912),
    ("miami", "FL"): (25.7617, -80.1918), ("tampa", "FL"): (27.9506, -82.4572),
    ("orlando", "FL"): (28.5384, -81.3789), ("jacksonville", "FL"): (30.3322, -81.6557),
    ("st. petersburg", "FL"): (27.7676, -82.6403),
    ("minneapolis", "MN"): (44.9778, -93.2650), ("st. paul", "MN"): (44.9537, -93.0900),
    ("st. louis", "MO"): (38.6270, -90.1994), ("kansas city", "MO"): (39.0997, -94.5786),
    ("portland", "OR"): (45.5152, -122.6784),
    ("salt lake city", "UT"): (40.7608, -111.8910),
    ("charlotte", "NC"): (35.2271, -80.8431), ("raleigh", "NC"): (35.7796, -78.6382),
    ("durham", "NC"): (35.9940, -78.8986),
    ("nashville", "TN"): (36.1627, -86.7816), ("memphis", "TN"): (35.1495, -90.0490),
    ("baltimore", "MD"): (39.2904, -76.6122),
    ("detroit", "MI"): (42.3314, -83.0458),
    ("cleveland", "OH"): (41.4993, -81.6944), ("columbus", "OH"): (39.9612, -82.9988),
    ("cincinnati", "OH"): (39.1031, -84.5120),
    ("indianapolis", "IN"): (39.7684, -86.1581),
    ("milwaukee", "WI"): (43.0389, -87.9065), ("madison", "WI"): (43.0722, -89.4008),
    ("albuquerque", "NM"): (35.0844, -106.6504), ("santa fe", "NM"): (35.6870, -105.9378),
    ("las vegas", "NV"): (36.1716, -115.1391), ("reno", "NV"): (39.5296, -119.8138),
    ("oklahoma city", "OK"): (35.4676, -97.5164), ("tulsa", "OK"): (36.1540, -95.9928),
    ("new orleans", "LA"): (29.9511, -90.0715), ("baton rouge", "LA"): (30.4515, -91.1871),
    ("louisville", "KY"): (38.2527, -85.7585),
    ("boise", "ID"): (43.6150, -116.2023),
    ("anchorage", "AK"): (61.2181, -149.9003),
    ("honolulu", "HI"): (21.3069, -157.8583),
    ("hartford", "CT"): (41.7658, -72.6734),
    ("providence", "RI"): (41.8240, -71.4128),
    ("omaha", "NE"): (41.2565, -95.9345),
    ("des moines", "IA"): (41.5868, -93.6250),
    ("little rock", "AR"): (34.7465, -92.2896),
    ("birmingham", "AL"): (33.5186, -86.8104), ("huntsville", "AL"): (34.7304, -86.5861),
    ("charleston", "SC"): (32.7765, -79.9311), ("columbia", "SC"): (34.0007, -81.0348),
    ("bozeman", "MT"): (45.6770, -111.0429),
    ("burlington", "VT"): (44.4759, -73.2121),
}

# Famous-city -> state, for "Greater Boston Area"-style text with no state.
# Only cities whose name maps to a single state in MAJOR_CITIES qualify.
_city_states: dict[str, list[str]] = {}
for (_city, _st) in MAJOR_CITIES:
    _city_states.setdefault(_city, []).append(_st)
CITY_TO_STATE: dict[str, str] = {
    c: sts[0] for c, sts in _city_states.items() if len(sts) == 1
}

_REMOTE_RE = re.compile(
    r"\b(remote|work[ -]from[ -]home|wfh|telecommute|telework|anywhere|virtual)\b",
    re.IGNORECASE,
)
_CITY_ST_RE = re.compile(r"([A-Za-z .'’-]+?),\s*([A-Za-z]{2})(?![A-Za-z])")
_USA_ONLY_RE = re.compile(
    r"^\W*(usa?|u\.s\.a?\.?|united states( of america)?|nationwide)\W*$", re.IGNORECASE
)
_METRO_NOISE_RE = re.compile(
    r"\b(greater|area|metro(politan)?|region)\b", re.IGNORECASE
)


def normalize_location(text: str) -> dict:
    """Map free-text location to a structured dict.

    Returns ``{"state": str | None, "lat": float | None,
    "lng": float | None, "remote": bool}``.

    Examples (see tests):
      "Boston, MA"          -> {"state": "MA", "lat": ..., "lng": ..., "remote": False}
      "Remote"              -> {"state": None, "lat": None, "lng": None, "remote": True}
      "Greater Boston Area" -> {"state": "MA", ...}
    """
    result: dict = {"state": None, "lat": None, "lng": None, "remote": False}
    text = (text or "").strip()
    if not text:
        return result

    if _REMOTE_RE.search(text):
        result["remote"] = True
        # keep parsing the remainder: "Remote - Austin, TX" still has a state
        text = _REMOTE_RE.sub(" ", text).strip(" ,;:-()/")
        if not text or _USA_ONLY_RE.match(text):
            return result

    # 1) "City, ST"
    m = _CITY_ST_RE.search(text)
    if m and m.group(2).upper() in STATE_CENTROIDS:
        _fill(result, m.group(1), m.group(2).upper())
        return result

    # 2) "City, Full State Name"
    if "," in text:
        head, tail = text.rsplit(",", 1)
        state = STATE_NAMES.get(tail.strip().lower())
        if state:
            _fill(result, head, state)
            return result

    lowered = text.lower()

    # 3) Full state name alone / embedded ("Texas", "Northern Virginia")
    for name, code in STATE_NAMES.items():
        if re.search(rf"\b{re.escape(name)}\b", lowered):
            _fill(result, None, code)
            return result

    # 4) Bare USPS code ("TX", "Remote - CO"); uppercase only to avoid words
    m = re.fullmatch(r"\W*([A-Z]{2})\W*", text)
    if m and m.group(1) in STATE_CENTROIDS:
        _fill(result, None, m.group(1))
        return result

    # 5) Famous city without a state ("Greater Boston Area", "Seattle")
    city = _METRO_NOISE_RE.sub(" ", lowered)
    city = re.sub(r"\s+", " ", city).strip(" ,;:-()/")
    state = CITY_TO_STATE.get(city)
    if state:
        _fill(result, city, state)
        return result

    return result


def _fill(result: dict, city: str | None, state: str) -> None:
    """Set state + best-available coords (city pin, else state centroid)."""
    result["state"] = state
    coords = None
    if city:
        # Try trailing suffixes so noise prefixes still hit the table:
        # "hybrid in portland" -> "in portland" -> "portland".
        words = city.strip().lower().split()
        for i in range(len(words)):
            coords = MAJOR_CITIES.get((" ".join(words[i:]), state))
            if coords:
                break
    if coords is None:
        coords = STATE_CENTROIDS.get(state)
    if coords:
        result["lat"], result["lng"] = coords


@lru_cache(maxsize=2048)
def census_geocode(address: str) -> tuple[float, float] | None:
    """Geocode a full street address via the free U.S. Census Geocoder.

    Network call (cached). Returns ``(lat, lng)`` or ``None`` — callers should
    fall back to :func:`normalize_location`'s centroid behavior on ``None``.
    """
    try:
        resp = httpx.get(
            "https://geocoding.geo.census.gov/geocoder/locations/onelineaddress",
            params={
                "address": address,
                "benchmark": "Public_AR_Current",
                "format": "json",
            },
            timeout=10,
        )
        resp.raise_for_status()
        matches = resp.json()["result"]["addressMatches"]
        if matches:
            coords = matches[0]["coordinates"]
            return float(coords["y"]), float(coords["x"])
    except (httpx.HTTPError, KeyError, ValueError):
        pass
    return None
