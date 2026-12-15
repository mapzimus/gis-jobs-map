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

import math
import re
from collections import defaultdict
from functools import lru_cache

import httpx

from .ma_towns import MA_TOWN_ALIASES, MA_TOWNS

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
    # New England towns — without these, Adzuna "Concord, NH" / "Lexington, MA"
    # collapse onto state centroids and stack dozens of pins in one spot.
    ("cambridge", "MA"): (42.3736, -71.1097),
    ("somerville", "MA"): (42.3876, -71.0995),
    ("brookline", "MA"): (42.3318, -71.1212),
    ("quincy", "MA"): (42.2529, -71.0023),
    ("newton", "MA"): (42.3370, -71.2092),
    ("waltham", "MA"): (42.3765, -71.2356),
    ("lexington", "MA"): (42.4473, -71.2245),
    ("bedford", "MA"): (42.4906, -71.2762),
    ("burlington", "MA"): (42.5047, -71.1956),
    ("woburn", "MA"): (42.4793, -71.1523),
    ("medford", "MA"): (42.4184, -71.1062),
    ("malden", "MA"): (42.4251, -71.0662),
    ("lynn", "MA"): (42.4668, -70.9495),
    ("salem", "MA"): (42.5195, -70.8967),
    ("beverly", "MA"): (42.5584, -70.8800),
    ("peabody", "MA"): (42.5279, -70.9287),
    ("gloucester", "MA"): (42.6159, -70.6620),
    ("lowell", "MA"): (42.6334, -71.3162),
    ("lawrence", "MA"): (42.7070, -71.1631),
    ("haverhill", "MA"): (42.7762, -71.0773),
    ("worcester", "MA"): (42.2626, -71.8023),
    ("springfield", "MA"): (42.1015, -72.5898),
    ("holyoke", "MA"): (42.2043, -72.6162),
    ("northampton", "MA"): (42.3251, -72.6412),
    ("amherst", "MA"): (42.3732, -72.5199),
    ("framingham", "MA"): (42.2793, -71.4162),
    ("natick", "MA"): (42.2834, -71.3495),
    ("marlborough", "MA"): (42.3459, -71.5523),
    ("northborough", "MA"): (42.3195, -71.6412),
    ("westborough", "MA"): (42.2695, -71.6162),
    ("acton", "MA"): (42.4851, -71.4328),
    ("concord", "MA"): (42.4604, -71.3489),
    ("maynard", "MA"): (42.4334, -71.4495),
    ("plymouth", "MA"): (41.9584, -70.6673),
    ("barnstable", "MA"): (41.7003, -70.3002),
    ("falmouth", "MA"): (41.5515, -70.6148),
    ("new bedford", "MA"): (41.6362, -70.9342),
    ("fall river", "MA"): (41.7015, -71.1550),
    ("taunton", "MA"): (41.9001, -71.0898),
    ("brockton", "MA"): (42.0834, -71.0184),
    ("attleboro", "MA"): (41.9445, -71.2856),
    ("pittsfield", "MA"): (42.4501, -73.2454),
    ("andover", "MA"): (42.6584, -71.1370),
    ("chelmsford", "MA"): (42.5998, -71.3673),
    ("billerica", "MA"): (42.5584, -71.2689),
    ("needham", "MA"): (42.2834, -71.2328),
    ("dedham", "MA"): (42.2418, -71.1662),
    ("braintree", "MA"): (42.2070, -71.0023),
    ("weymouth", "MA"): (42.2209, -70.9398),
    ("hingham", "MA"): (42.2418, -70.8898),
    ("scituate", "MA"): (42.1951, -70.7259),
    ("marshfield", "MA"): (42.0918, -70.7059),
    ("manchester", "NH"): (42.9956, -71.4548),
    ("nashua", "NH"): (42.7654, -71.4676),
    ("concord", "NH"): (43.2081, -71.5376),
    ("portsmouth", "NH"): (43.0718, -70.7626),
    ("dover", "NH"): (43.1979, -70.8737),
    ("rochester", "NH"): (43.3045, -70.9756),
    ("keene", "NH"): (42.9337, -72.2781),
    ("lebanon", "NH"): (43.6423, -72.2518),
    ("hanover", "NH"): (43.7022, -72.2896),
    ("claremont", "NH"): (43.3767, -72.3465),
    ("merrimack", "NH"): (42.8651, -71.4934),
    ("bedford", "NH"): (42.9465, -71.5159),
    ("derry", "NH"): (42.8806, -71.3273),
    ("salem", "NH"): (42.7884, -71.2009),
    ("hudson", "NH"): (42.7648, -71.4398),
    ("exeter", "NH"): (42.9815, -70.9478),
    ("durham", "NH"): (43.1340, -70.9262),
    ("etna", "NH"): (43.6923, -72.2137),
    ("warwick", "RI"): (41.7001, -71.4162),
    ("cranston", "RI"): (41.7798, -71.4373),
    ("pawtucket", "RI"): (41.8787, -71.3826),
    ("newport", "RI"): (41.4901, -71.3128),
    ("east providence", "RI"): (41.8137, -71.3701),
    ("woonsocket", "RI"): (42.0029, -71.5148),
    ("new haven", "CT"): (41.3083, -72.9279),
    ("stamford", "CT"): (41.0534, -73.5387),
    ("bridgeport", "CT"): (41.1865, -73.1952),
    ("norwalk", "CT"): (41.1177, -73.4082),
    ("danbury", "CT"): (41.3948, -73.4540),
    ("waterbury", "CT"): (41.5582, -73.0515),
    ("new london", "CT"): (41.3557, -72.0995),
    ("middletown", "CT"): (41.5623, -72.6509),
    ("bristol", "CT"): (41.6718, -72.9493),
    ("fairfield", "CT"): (41.1412, -73.2637),
    ("greenwich", "CT"): (41.0262, -73.6282),
    ("west hartford", "CT"): (41.7620, -72.7420),
    ("cheshire", "CT"): (41.4987, -72.9007),
    ("south windsor", "CT"): (41.8323, -72.6201),
    ("plainville", "CT"): (41.6745, -72.8582),
    ("portland", "ME"): (43.6591, -70.2568),
    ("south portland", "ME"): (43.6415, -70.2409),
    ("augusta", "ME"): (44.3106, -69.7795),
    ("bangor", "ME"): (44.8016, -68.7712),
    ("brunswick", "ME"): (43.9145, -69.9653),
    ("biddeford", "ME"): (43.4926, -70.4534),
    ("saco", "ME"): (43.5009, -70.4428),
    ("lewiston", "ME"): (44.1004, -70.2148),
    ("new gloucester", "ME"): (43.9629, -70.2826),
    ("montpelier", "VT"): (44.2601, -72.5754),
    ("south burlington", "VT"): (44.4670, -73.1710),
    ("rutland", "VT"): (43.6106, -72.9726),
    ("brattleboro", "VT"): (42.8509, -72.5579),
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

# --- International reference data ---------------------------------------------
# The hunt includes REMOTE roles at non-US employers (workable from Salem MA),
# so locations like "Helsinki, Finland" or bare "London" must resolve to a
# country + coordinates for the globe view. On-site non-US roles are dropped
# by scope.py — but only if we can tell they're non-US in the first place.

COUNTRY_NAMES: dict[str, str] = {
    "united states": "US", "usa": "US", "u.s.": "US", "u.s.a.": "US",
    "united kingdom": "GB", "uk": "GB", "great britain": "GB", "england": "GB",
    "scotland": "GB", "wales": "GB", "northern ireland": "GB",
    "ireland": "IE", "germany": "DE", "deutschland": "DE", "france": "FR",
    "spain": "ES", "portugal": "PT", "italy": "IT", "netherlands": "NL",
    "the netherlands": "NL", "belgium": "BE", "luxembourg": "LU",
    "switzerland": "CH", "austria": "AT", "denmark": "DK", "sweden": "SE",
    "norway": "NO", "finland": "FI", "iceland": "IS", "estonia": "EE",
    "latvia": "LV", "lithuania": "LT", "poland": "PL", "czech republic": "CZ",
    "czechia": "CZ", "slovakia": "SK", "hungary": "HU", "romania": "RO",
    "bulgaria": "BG", "greece": "GR", "croatia": "HR", "slovenia": "SI",
    "serbia": "RS", "ukraine": "UA", "turkey": "TR",
    "canada": "CA", "mexico": "MX", "brazil": "BR", "argentina": "AR",
    "chile": "CL", "colombia": "CO", "peru": "PE", "uruguay": "UY",
    "costa rica": "CR", "japan": "JP", "south korea": "KR", "korea": "KR",
    "china": "CN", "taiwan": "TW", "hong kong": "HK", "singapore": "SG",
    "india": "IN", "indonesia": "ID", "philippines": "PH", "vietnam": "VN",
    "thailand": "TH", "malaysia": "MY", "australia": "AU", "new zealand": "NZ",
    "israel": "IL", "united arab emirates": "AE", "uae": "AE",
    "saudi arabia": "SA", "qatar": "QA", "egypt": "EG", "kenya": "KE",
    "nigeria": "NG", "ghana": "GH", "south africa": "ZA",
}

COUNTRY_CENTROIDS: dict[str, tuple[float, float]] = {
    "US": (39.8, -98.6), "GB": (54.0, -2.5), "IE": (53.4, -8.0),
    "DE": (51.1, 10.4), "FR": (46.6, 2.5), "ES": (40.2, -3.6),
    "PT": (39.6, -8.0), "IT": (42.8, 12.5), "NL": (52.2, 5.3),
    "BE": (50.6, 4.7), "LU": (49.8, 6.1), "CH": (46.8, 8.2),
    "AT": (47.6, 14.1), "DK": (56.0, 9.5), "SE": (62.0, 15.0),
    "NO": (61.2, 9.5), "FI": (63.2, 26.0), "IS": (64.9, -18.6),
    "EE": (58.7, 25.5), "LV": (56.9, 24.9), "LT": (55.3, 23.9),
    "PL": (52.1, 19.4), "CZ": (49.8, 15.3), "SK": (48.7, 19.7),
    "HU": (47.2, 19.4), "RO": (45.9, 25.0), "BG": (42.8, 25.2),
    "GR": (39.0, 22.0), "HR": (45.6, 16.4), "SI": (46.1, 14.8),
    "RS": (44.2, 20.9), "UA": (49.0, 31.4), "TR": (39.0, 35.0),
    "CA": (56.1, -106.3), "MX": (23.9, -102.5), "BR": (-10.8, -52.9),
    "AR": (-35.4, -65.2), "CL": (-37.7, -71.4), "CO": (4.6, -74.1),
    "PE": (-9.2, -75.0), "UY": (-32.8, -56.0), "CR": (9.9, -84.2),
    "JP": (36.6, 138.2), "KR": (36.4, 127.8), "CN": (36.6, 103.9),
    "TW": (23.8, 121.0), "HK": (22.3, 114.2), "SG": (1.35, 103.82),
    "IN": (22.9, 79.6), "ID": (-2.2, 117.4), "PH": (12.9, 122.9),
    "VN": (16.6, 106.3), "TH": (15.1, 101.0), "MY": (3.8, 109.7),
    "AU": (-25.7, 134.5), "NZ": (-41.8, 172.8), "IL": (31.4, 35.0),
    "AE": (24.35, 54.4), "SA": (24.0, 44.6), "QA": (25.3, 51.2),
    "EG": (26.6, 29.8), "KE": (0.6, 37.8), "NG": (9.6, 8.1),
    "GH": (7.9, -1.0), "ZA": (-29.0, 25.1),
}

# Unambiguous international cities seen in remote-geo job postings. City names
# that collide with common US cities (Cambridge, Birmingham, Portland,
# Manchester...) are deliberately absent — those resolve via US tables or not
# at all rather than mis-pinning abroad.
WORLD_CITIES: dict[str, tuple[str, float, float]] = {
    "london": ("GB", 51.5074, -0.1278), "edinburgh": ("GB", 55.9533, -3.1883),
    "glasgow": ("GB", 55.8642, -4.2518), "bristol": ("GB", 51.4545, -2.5879),
    "dublin": ("IE", 53.3498, -6.2603), "cork": ("IE", 51.8985, -8.4756),
    "berlin": ("DE", 52.5200, 13.4050), "munich": ("DE", 48.1351, 11.5820),
    "hamburg": ("DE", 53.5511, 9.9937), "cologne": ("DE", 50.9375, 6.9603),
    "frankfurt": ("DE", 50.1109, 8.6821),
    "paris": ("FR", 48.8566, 2.3522), "lyon": ("FR", 45.7640, 4.8357),
    "toulouse": ("FR", 43.6047, 1.4442),
    "madrid": ("ES", 40.4168, -3.7038), "barcelona": ("ES", 41.3874, 2.1686),
    "valencia": ("ES", 39.4699, -0.3763),
    "lisbon": ("PT", 38.7223, -9.1393), "porto": ("PT", 41.1579, -8.6291),
    "rome": ("IT", 41.9028, 12.4964), "milan": ("IT", 45.4642, 9.1900),
    "amsterdam": ("NL", 52.3676, 4.9041), "rotterdam": ("NL", 51.9244, 4.4777),
    "utrecht": ("NL", 52.0907, 5.1214), "the hague": ("NL", 52.0705, 4.3007),
    "brussels": ("BE", 50.8503, 4.3517), "ghent": ("BE", 51.0543, 3.7174),
    "copenhagen": ("DK", 55.6761, 12.5683), "aarhus": ("DK", 56.1629, 10.2039),
    "stockholm": ("SE", 59.3293, 18.0686), "gothenburg": ("SE", 57.7089, 11.9746),
    "oslo": ("NO", 59.9139, 10.7522),
    "helsinki": ("FI", 60.1699, 24.9384), "espoo": ("FI", 60.2055, 24.6559),
    "reykjavik": ("IS", 64.1466, -21.9426),
    "tallinn": ("EE", 59.4370, 24.7536), "riga": ("LV", 56.9496, 24.1052),
    "vilnius": ("LT", 54.6872, 25.2797),
    "warsaw": ("PL", 52.2297, 21.0122), "krakow": ("PL", 50.0647, 19.9450),
    "wroclaw": ("PL", 51.1079, 17.0385), "gdansk": ("PL", 54.3520, 18.6466),
    "prague": ("CZ", 50.0755, 14.4378), "brno": ("CZ", 49.1951, 16.6068),
    "vienna": ("AT", 48.2082, 16.3738),
    "zurich": ("CH", 47.3769, 8.5417), "geneva": ("CH", 46.2044, 6.1432),
    "basel": ("CH", 47.5596, 7.5886), "bern": ("CH", 46.9480, 7.4474),
    "athens": ("GR", 37.9838, 23.7275),
    "bucharest": ("RO", 44.4268, 26.1025), "sofia": ("BG", 42.6977, 23.3219),
    "budapest": ("HU", 47.4979, 19.0402), "zagreb": ("HR", 45.8150, 15.9819),
    "belgrade": ("RS", 44.7866, 20.4489), "kyiv": ("UA", 50.4501, 30.5234),
    "istanbul": ("TR", 41.0082, 28.9784), "ankara": ("TR", 39.9334, 32.8597),
    "toronto": ("CA", 43.6532, -79.3832), "vancouver": ("CA", 49.2827, -123.1207),
    "montreal": ("CA", 45.5017, -73.5673), "ottawa": ("CA", 45.4215, -75.6972),
    "calgary": ("CA", 51.0447, -114.0719), "edmonton": ("CA", 53.5461, -113.4938),
    "winnipeg": ("CA", 49.8951, -97.1384), "halifax": ("CA", 44.6488, -63.5752),
    "quebec city": ("CA", 46.8139, -71.2080),
    "mexico city": ("MX", 19.4326, -99.1332), "guadalajara": ("MX", 20.6597, -103.3496),
    "monterrey": ("MX", 25.6866, -100.3161),
    "sao paulo": ("BR", -23.5505, -46.6333), "são paulo": ("BR", -23.5505, -46.6333),
    "rio de janeiro": ("BR", -22.9068, -43.1729),
    "buenos aires": ("AR", -34.6037, -58.3816), "santiago": ("CL", -33.4489, -70.6693),
    "bogota": ("CO", 4.7110, -74.0721), "bogotá": ("CO", 4.7110, -74.0721),
    "lima": ("PE", -12.0464, -77.0428), "montevideo": ("UY", -34.9011, -56.1645),
    "tokyo": ("JP", 35.6762, 139.6503), "osaka": ("JP", 34.6937, 135.5023),
    "seoul": ("KR", 37.5665, 126.9780), "taipei": ("TW", 25.0330, 121.5654),
    "bengaluru": ("IN", 12.9716, 77.5946), "bangalore": ("IN", 12.9716, 77.5946),
    "mumbai": ("IN", 19.0760, 72.8777), "new delhi": ("IN", 28.6139, 77.2090),
    "hyderabad": ("IN", 17.3850, 78.4867), "pune": ("IN", 18.5204, 73.8567),
    "chennai": ("IN", 13.0827, 80.2707),
    "jakarta": ("ID", -6.2088, 106.8456), "manila": ("PH", 14.5995, 120.9842),
    "hanoi": ("VN", 21.0278, 105.8342), "ho chi minh city": ("VN", 10.8231, 106.6297),
    "bangkok": ("TH", 13.7563, 100.5018), "kuala lumpur": ("MY", 3.1390, 101.6869),
    "sydney": ("AU", -33.8688, 151.2093), "melbourne": ("AU", -37.8136, 144.9631),
    "brisbane": ("AU", -27.4698, 153.0251), "perth": ("AU", -31.9505, 115.8605),
    "adelaide": ("AU", -34.9285, 138.6007), "canberra": ("AU", -35.2809, 149.1300),
    "auckland": ("NZ", -36.8509, 174.7645), "wellington": ("NZ", -41.2865, 174.7762),
    "christchurch": ("NZ", -43.5321, 172.6362),
    "tel aviv": ("IL", 32.0853, 34.7818),
    "dubai": ("AE", 25.2048, 55.2708), "abu dhabi": ("AE", 24.4539, 54.3773),
    "riyadh": ("SA", 24.7136, 46.6753), "doha": ("QA", 25.2854, 51.5310),
    "cairo": ("EG", 30.0444, 31.2357), "nairobi": ("KE", -1.2921, 36.8219),
    "lagos": ("NG", 6.5244, 3.3792), "accra": ("GH", 5.6037, -0.1870),
    "cape town": ("ZA", -33.9249, 18.4241), "johannesburg": ("ZA", -26.2041, 28.0473),
}

# Canadian provinces: "Toronto, ON" must resolve to Canada, not fall through
# the USPS-code path (ON is not a US state, but the shape looks identical).
CA_PROVINCE_CODES: dict[str, tuple[float, float]] = {
    "ON": (50.0, -85.8), "QC": (52.9, -71.9), "BC": (54.6, -125.6),
    "AB": (55.0, -115.0), "MB": (54.4, -97.5), "SK": (54.4, -105.9),
    "NS": (45.1, -63.0), "NB": (46.6, -66.4), "NL": (53.2, -57.7),
    "PE": (46.4, -63.3), "YT": (63.6, -135.8), "NT": (64.5, -119.4),
    "NU": (66.0, -85.0),
}
CA_PROVINCE_NAMES: dict[str, str] = {
    "ontario": "ON", "quebec": "QC", "british columbia": "BC", "alberta": "AB",
    "manitoba": "MB", "saskatchewan": "SK", "nova scotia": "NS",
    "new brunswick": "NB", "newfoundland and labrador": "NL",
    "prince edward island": "PE",
}

# Famous-city -> state, for "Greater Boston Area"-style text with no state.
# Only cities whose name maps to a single state in MAJOR_CITIES qualify.
_city_states: dict[str, list[str]] = {}
for (_city, _st) in MAJOR_CITIES:
    _city_states.setdefault(_city, []).append(_st)
CITY_TO_STATE: dict[str, str] = {
    c: sts[0] for c, sts in _city_states.items() if len(sts) == 1
}

# Neighborhood / district labels → a city we can pin. Adzuna often emits
# "Harvard Square, Massachusetts" or "South Boston, MA" which are not in
# MAJOR_CITIES and would otherwise fall back to the state centroid.
PLACE_ALIASES: dict[tuple[str, str], str] = {
    ("harvard square", "MA"): "cambridge",
    ("kendall square", "MA"): "cambridge",
    ("central square", "MA"): "cambridge",
    ("inman square", "MA"): "cambridge",
    ("davis square", "MA"): "somerville",
    ("union square", "MA"): "somerville",
    ("south boston", "MA"): "boston",
    ("east boston", "MA"): "boston",
    ("north end", "MA"): "boston",
    ("back bay", "MA"): "boston",
    ("seaport", "MA"): "boston",
    ("financial district", "MA"): "boston",
    ("downtown crossing", "MA"): "boston",
    ("fenway", "MA"): "boston",
    ("allston", "MA"): "boston",
    ("brighton", "MA"): "boston",
    ("roxbury", "MA"): "boston",
    ("dorchester", "MA"): "boston",
    ("jamaica plain", "MA"): "boston",
    ("charlestown", "MA"): "boston",
    ("west roxbury", "MA"): "boston",
    ("mattapan", "MA"): "boston",
    ("hyde park", "MA"): "boston",
    ("south norwalk", "CT"): "norwalk",
    ("talcott village", "CT"): "west hartford",
    ("west side", "MA"): "worcester",  # common Adzuna area label near Worcester
}

# Known employer HQs for remote / vague-location postings. Keys are lowercase
# substrings matched against employer name. Prefer posting location when it
# already resolves to a city pin; only use HQ when the pin would be a state
# or country centroid (or missing).
EMPLOYER_HQ: dict[str, tuple[float, float, str | None, str | None]] = {
    # lat, lng, city, country_or_state_code (US state or ISO country)
    "esri": (34.0556, -117.1825, "Redlands", "US"),
    "iceye": (60.2055, 24.6559, "Espoo", "FI"),
    "planet labs": (37.7749, -122.4194, "San Francisco", "US"),
    "planet ": (37.7749, -122.4194, "San Francisco", "US"),
    "mapbox": (38.9072, -77.0369, "Washington", "US"),
    "muon space": (37.3861, -122.0839, "Mountain View", "US"),
    "blacksky": (38.9072, -77.0369, "Washington", "US"),
    "spire": (37.7749, -122.4194, "San Francisco", "US"),
    "development seed": (38.9072, -77.0369, "Washington", "US"),
    "element 84": (38.8048, -77.0469, "Alexandria", "US"),
    "woolpert": (39.7589, -84.1916, "Dayton", "US"),
    "maxar": (39.7392, -104.9903, "Westminster", "US"),
    "hexagon": (59.3293, 18.0686, "Stockholm", "SE"),
    "trimble": (37.5485, -121.9886, "Westminster", "US"),
    "autodesk": (37.7749, -122.4194, "San Francisco", "US"),
    "foursquare": (40.7128, -74.0060, "New York", "US"),
    "skydio": (37.5485, -121.9886, "Redwood City", "US"),
    "open gov": (37.3861, -122.0839, "San Francisco", "US"),
    "opengov": (37.3861, -122.0839, "San Francisco", "US"),
    "civilgrid": (37.7749, -122.4194, "San Francisco", "US"),
    "mitre": (42.4473, -71.2245, "Lexington", "US"),
    "lincoln laboratory": (42.4473, -71.2245, "Lexington", "US"),
    "lincoln lab": (42.4473, -71.2245, "Lexington", "US"),
    "bsc group": (42.3601, -71.0589, "Boston", "US"),
    "chloris": (42.3601, -71.0589, "Boston", "US"),
    "commonwealth of massachusetts": (42.3601, -71.0589, "Boston", "US"),
    "vannevar": (38.9072, -77.0369, "Washington", "US"),
    "radiant earth": (38.9072, -77.0369, "Washington", "US"),
    "overstory": (52.3676, 4.9041, "Amsterdam", "NL"),
    "sylvera": (51.5074, -0.1278, "London", "GB"),
    "hawkeye 360": (38.9072, -77.0369, "Herndon", "US"),
    "albedo": (37.7749, -122.4194, "San Francisco", "US"),
    "slingshot": (39.7392, -104.9903, "Colorado", "US"),
}

_REMOTE_RE = re.compile(
    r"\b(remote|work[ -]from[ -]home|wfh|telecommute|telework|anywhere|virtual"
    r"|worldwide|global|distributed)\b",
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

    Returns ``{"state": str | None, "country": str | None,
    "lat": float | None, "lng": float | None, "remote": bool}``.

    Examples (see tests):
      "Boston, MA"          -> {"state": "MA", "country": "US", ..., "remote": False}
      "Remote"              -> {"state": None, "country": None, ..., "remote": True}
      "Helsinki, Finland"   -> {"state": None, "country": "FI", "lat": ..., ...}
      "Toronto, ON"         -> {"state": None, "country": "CA", ...}
    """
    result: dict = {
        "state": None, "country": None, "lat": None, "lng": None, "remote": False,
    }
    text = (text or "").strip()
    if not text:
        return result

    if _REMOTE_RE.search(text):
        result["remote"] = True
        # keep parsing the remainder: "Remote - Austin, TX" still has a state,
        # "Remote - Germany" still has a country.
        text = _REMOTE_RE.sub(" ", text).strip(" ,;:-()/")
        if not text:
            return result
        if _USA_ONLY_RE.match(text):
            result["country"] = "US"
            return result

    # 0) Country-only USA phrasing without remote ("United States", "USA")
    if _USA_ONLY_RE.match(text):
        result["country"] = "US"
        return result

    # 1) "City, ST" (US) or "City, PROV" (Canada — same shape, different table)
    m = _CITY_ST_RE.search(text)
    if m:
        code = m.group(2).upper()
        if code in STATE_CENTROIDS:
            _fill(result, m.group(1), code)
            return result
        if code in CA_PROVINCE_CODES:
            _fill_country(result, m.group(1), "CA", CA_PROVINCE_CODES[code])
            return result

    # 2) "City, Full State Name" / "City, Country" / "City, Province"
    if "," in text:
        head, tail = text.rsplit(",", 1)
        tail_l = tail.strip().lower()
        state = STATE_NAMES.get(tail_l)
        if state:
            _fill(result, head, state)
            return result
        country = COUNTRY_NAMES.get(tail_l)
        if country:
            _fill_country(result, head, country)
            return result
        province = CA_PROVINCE_NAMES.get(tail_l)
        if province:
            _fill_country(result, head, "CA", CA_PROVINCE_CODES[province])
            return result

    lowered = text.lower()

    # 3) Full state name alone / embedded ("Texas", "Northern Virginia")
    for name, code in STATE_NAMES.items():
        if re.search(rf"\b{re.escape(name)}\b", lowered):
            _fill(result, None, code)
            return result

    # 4) Bare USPS code ("TX", "Remote - CO"); uppercase only to avoid words
    m = re.fullmatch(r"\W*([A-Z]{2})\W*", text)
    if m:
        if m.group(1) in STATE_CENTROIDS:
            _fill(result, None, m.group(1))
            return result
        if m.group(1) in CA_PROVINCE_CODES:
            _fill_country(result, None, "CA", CA_PROVINCE_CODES[m.group(1)])
            return result

    # 5) Famous US city without a state ("Greater Boston Area", "Seattle")
    city = _METRO_NOISE_RE.sub(" ", lowered)
    city = re.sub(r"\s+", " ", city).strip(" ,;:-()/")
    state = CITY_TO_STATE.get(city)
    if state:
        _fill(result, city, state)
        return result

    # 6) International city alone ("London", "Helsinki")
    world = WORLD_CITIES.get(city)
    if world:
        code, lat, lng = world
        result["country"] = code
        result["lat"], result["lng"] = lat, lng
        return result

    # 7) Country name alone / embedded ("Finland", "Remote in Germany").
    #    Checked LAST: US state names win ("Georgia" is the state, not the
    #    country, in a US-centric job market).
    for name, code in COUNTRY_NAMES.items():
        if re.search(rf"\b{re.escape(name)}\b", lowered):
            result["country"] = code
            coords = COUNTRY_CENTROIDS.get(code)
            if coords:
                result["lat"], result["lng"] = coords
            return result

    return result


def _fill(result: dict, city: str | None, state: str) -> None:
    """Set US state + best-available coords (city pin, else state centroid)."""
    result["state"] = state
    result["country"] = "US"
    coords = None
    if city:
        # Try trailing suffixes so noise prefixes still hit the table:
        # "hybrid in portland" -> "in portland" -> "portland".
        words = city.strip().lower().split()
        for i in range(len(words)):
            key = " ".join(words[i:])
            alias = PLACE_ALIASES.get((key, state))
            lookup = alias or key
            coords = MAJOR_CITIES.get((lookup, state))
            if coords is None and state == "MA":
                # Every Massachusetts town has a pin (ma_towns.py), so the
                # commute rule in worth.py can judge the drive from Salem.
                # MAJOR_CITIES is tried first: its pins are city centers.
                coords = MA_TOWNS.get(MA_TOWN_ALIASES.get(lookup, lookup))
            if coords:
                break
    if coords is None:
        coords = STATE_CENTROIDS.get(state)
    if coords:
        result["lat"], result["lng"] = coords


def lookup_employer_hq(employer: str) -> tuple[float, float] | None:
    """Return HQ coordinates for a known geospatial employer, if any."""
    name = (employer or "").strip().lower()
    if not name:
        return None
    for needle, (lat, lng, _city, _region) in EMPLOYER_HQ.items():
        if needle in name:
            return lat, lng
    return None


def is_state_or_country_centroid(lat: float, lng: float) -> bool:
    """True when coords match a coarse centroid (not a city pin)."""
    for coords in STATE_CENTROIDS.values():
        if abs(coords[0] - lat) < 1e-4 and abs(coords[1] - lng) < 1e-4:
            return True
    for coords in COUNTRY_CENTROIDS.values():
        if abs(coords[0] - lat) < 1e-4 and abs(coords[1] - lng) < 1e-4:
            return True
    return False


def spread_colocated_pins(
    jobs: list,
    *,
    radius_deg: float = 0.22,
) -> list:
    """Nudge jobs that share an exact lat/lng so stacked pins fan out.

    Same-city postings (many \"Boston, MA\" Adzuna hits) otherwise render as one
    overlapping marker — and MapLibre clustering makes that look like a single
    standardized blob on the globe. Radius ~0.22° (~15–20 km near Boston) is
    large enough to separate when zoomed into New England, still local.
    """
    groups: dict[tuple[float, float], list] = defaultdict(list)
    for job in jobs:
        if job.lat is None or job.lng is None:
            continue
        key = (round(job.lat, 5), round(job.lng, 5))
        groups[key].append(job)

    updates: dict[str, tuple[float, float]] = {}
    for (base_lat, base_lng), group in groups.items():
        if len(group) < 2:
            continue
        ordered = sorted(group, key=lambda j: j.id)
        for i, job in enumerate(ordered):
            angle = i * 2.399963229728653  # golden angle
            dist = radius_deg * ((i + 1) ** 0.5) / (len(ordered) ** 0.5)
            cos_lat = max(0.2, abs(math.cos(math.radians(base_lat))))
            updates[job.id] = (
                base_lat + dist * math.sin(angle),
                base_lng + (dist * math.cos(angle)) / cos_lat,
            )

    if not updates:
        return jobs
    out = []
    for job in jobs:
        if job.id in updates:
            lat, lng = updates[job.id]
            out.append(job.model_copy(update={"lat": lat, "lng": lng}))
        else:
            out.append(job)
    return out


def _fill_country(
    result: dict,
    city: str | None,
    country: str,
    fallback: tuple[float, float] | None = None,
) -> None:
    """Set a non-US country + best coords (world-city pin, else centroid)."""
    result["country"] = country
    coords = None
    if city:
        words = city.strip().lower().split()
        for i in range(len(words)):
            hit = WORLD_CITIES.get(" ".join(words[i:]))
            if hit and hit[0] == country:
                coords = (hit[1], hit[2])
                break
    if coords is None:
        coords = fallback or COUNTRY_CENTROIDS.get(country)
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
