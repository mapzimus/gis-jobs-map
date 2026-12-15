"""Tests for location normalization — pure logic, no network.

These pin the verification cases from PLAN.md ("Verification", item 5) plus the
messy real-world shapes job boards actually emit.
"""

from __future__ import annotations

import pytest

from gisjobs.geocode import normalize_location


def test_city_state_abbrev():
    loc = normalize_location("Boston, MA")
    assert loc["state"] == "MA"
    assert loc["remote"] is False
    # plausible coords for Boston
    assert 41 < loc["lat"] < 43
    assert -72 < loc["lng"] < -70


def test_plain_remote():
    loc = normalize_location("Remote")
    assert loc == {
        "state": None, "country": None, "lat": None, "lng": None, "remote": True,
    }


def test_greater_metro_area():
    loc = normalize_location("Greater Boston Area")
    assert loc["state"] == "MA"
    assert loc["lat"] is not None


def test_city_full_state_name():
    loc = normalize_location("Denver, Colorado")
    assert loc["state"] == "CO"
    assert 39 < loc["lat"] < 40.5


def test_state_only_full_name_gets_centroid():
    loc = normalize_location("Texas")
    assert loc["state"] == "TX"
    assert loc["lat"] is not None and loc["lng"] is not None
    assert loc["remote"] is False


def test_remote_with_state_keeps_both():
    loc = normalize_location("Remote - Austin, TX")
    assert loc["remote"] is True
    assert loc["state"] == "TX"


def test_remote_nationwide_variants():
    for text in ("Remote (United States)", "Remote, USA", "Work from home"):
        loc = normalize_location(text)
        assert loc["remote"] is True, text
        assert loc["state"] is None, text


def test_unknown_city_known_state_falls_back_to_centroid():
    loc = normalize_location("Tiny Hamlet, WY")
    assert loc["state"] == "WY"
    # centroid, not None — vague locations still land on the map
    assert 40 < loc["lat"] < 46


def test_washington_dc():
    loc = normalize_location("Washington, DC")
    assert loc["state"] == "DC"
    assert 38 < loc["lat"] < 39.5


def test_unparseable_text_is_all_none():
    loc = normalize_location("Multiple Locations")
    assert loc == {
        "state": None, "country": None, "lat": None, "lng": None, "remote": False,
    }


def test_empty_and_whitespace():
    for text in ("", "   "):
        assert normalize_location(text) == {
            "state": None, "country": None, "lat": None, "lng": None,
            "remote": False,
        }


# --- International locations (remote-employer geography for the globe) --------

def test_us_locations_carry_country_code():
    assert normalize_location("Boston, MA")["country"] == "US"
    assert normalize_location("United States")["country"] == "US"


@pytest.mark.parametrize("text,country", [
    ("Helsinki, Finland", "FI"),
    ("London, United Kingdom", "GB"),
    ("Remote - Germany", "DE"),
    ("Berlin", "DE"),
    ("London", "GB"),
    ("Amsterdam, Netherlands", "NL"),
    ("Sydney", "AU"),
    ("Finland", "FI"),
])
def test_international_locations_resolve_country(text, country):
    loc = normalize_location(text)
    assert loc["country"] == country
    assert loc["lat"] is not None and loc["lng"] is not None
    assert loc["state"] is None


def test_remote_germany_is_still_remote():
    loc = normalize_location("Remote - Germany")
    assert loc["remote"] is True and loc["country"] == "DE"


def test_toronto_province_code_is_canada_not_a_us_state():
    """ON looks exactly like a USPS code but must resolve to Canada."""
    loc = normalize_location("Toronto, ON")
    assert loc["country"] == "CA"
    assert loc["state"] is None
    assert loc["lat"] == pytest.approx(43.65, abs=0.1)


def test_georgia_stays_the_us_state():
    """US state names win over country names in a US-centric market."""
    assert normalize_location("Georgia")["state"] == "GA"
    assert normalize_location("Georgia")["country"] == "US"


def test_worldwide_counts_as_remote():
    assert normalize_location("Worldwide")["remote"] is True


def test_lowercase_input_still_parses():
    loc = normalize_location("seattle, wa")
    assert loc["state"] == "WA"
    assert 47 < loc["lat"] < 48


def test_hybrid_phrasing():
    loc = normalize_location("Hybrid remote in Portland, OR")
    assert loc["remote"] is True
    assert loc["state"] == "OR"
    # precise Portland coords, not the Oregon centroid
    assert 45 < loc["lat"] < 46


def test_ne_town_pins_not_state_centroid():
    from gisjobs.geocode import STATE_CENTROIDS, normalize_location

    loc = normalize_location("Concord, NH")
    assert loc["state"] == "NH"
    assert loc["lat"] != STATE_CENTROIDS["NH"][0]
    assert 43.1 < loc["lat"] < 43.3

    loc = normalize_location("Lexington, Massachusetts")
    assert loc["state"] == "MA"
    assert abs(loc["lat"] - 42.4473) < 0.01


def test_neighborhood_alias_harvard_square():
    loc = normalize_location("Harvard Square, Massachusetts")
    assert loc["state"] == "MA"
    # Cambridge, not MA centroid
    assert 42.35 < loc["lat"] < 42.40
    assert -71.15 < loc["lng"] < -71.08


def test_employer_hq_lookup():
    from gisjobs.geocode import lookup_employer_hq

    assert lookup_employer_hq("Esri") == (34.0556, -117.1825)
    assert lookup_employer_hq("ICEYE Oy")[0] > 60.0
    assert lookup_employer_hq("Random Corp") is None


def test_spread_colocated_pins_fans_out():
    from gisjobs.geocode import spread_colocated_pins
    from gisjobs.models import Job, SourceType

    def _job(i: int) -> Job:
        return Job(
            id=f"job-{i}",
            title=f"GIS Analyst {i}",
            employer="Acme",
            sourceUrl=f"https://example.com/{i}",
            sourceType=SourceType.AGGREGATOR,
            lat=42.3601,
            lng=-71.0589,
            firstSeen="2026-08-07T00:00:00Z",
            trustScore=50,
            worthScore=50,
        )

    spread = spread_colocated_pins([_job(0), _job(1), _job(2)])
    coords = {(round(j.lat, 5), round(j.lng, 5)) for j in spread}
    assert len(coords) == 3


# --- Massachusetts town list (ma_towns.py) ------------------------------------

def test_every_massachusetts_town_gets_its_own_pin():
    from gisjobs.geocode import is_state_or_country_centroid
    from gisjobs.ma_towns import MA_TOWNS
    assert len(MA_TOWNS) == 351
    for name in MA_TOWNS:
        loc = normalize_location(f"{name.title()}, MA")
        assert loc["state"] == "MA", name
        assert not is_state_or_country_centroid(loc["lat"], loc["lng"]), name
        # Inside the state's bounding box.
        assert 41.2 < loc["lat"] < 42.9 and -73.6 < loc["lng"] < -69.9, name


def test_small_towns_no_longer_fall_back_to_the_state_centroid():
    westford = normalize_location("Westford, MA - Hybrid")
    assert abs(westford["lat"] - 42.58) < 0.05 and abs(westford["lng"] + 71.44) < 0.05
    ipswich = normalize_location("Ipswich, Massachusetts")
    assert abs(ipswich["lat"] - 42.68) < 0.06 and abs(ipswich["lng"] + 70.84) < 0.06
    assert normalize_location("Manchester, MA")["lat"] == normalize_location(
        "Manchester-by-the-Sea, MA")["lat"]


def test_city_center_pins_still_win_over_the_town_list():
    boston = normalize_location("Boston, MA")
    assert (boston["lat"], boston["lng"]) == (42.3601, -71.0589)


def test_town_list_is_massachusetts_only():
    """Salem NH, Lee NH and Florida (the state) must not borrow a MA pin."""
    from gisjobs.ma_towns import MA_TOWNS
    assert normalize_location("Lee, NH")["lat"] != MA_TOWNS["lee"][0]
    assert normalize_location("Florida")["state"] == "FL"
    assert normalize_location("Washington")["state"] != "MA"