from arrivals import estimate_arrivals, group_trips

NOW = 1_000_000

# A bus goes east from A to C, then back west to A. One stop every 10 minutes.
STOPS = {
    "A": {"stop_lat": "3.10", "stop_lon": "101.70"},
    "B": {"stop_lat": "3.10", "stop_lon": "101.71"},
    "C": {"stop_lat": "3.10", "stop_lon": "101.72"},
    "B2": {"stop_lat": "3.10", "stop_lon": "101.71"},
}
ROWS = [
    {"trip_id": "T", "stop_id": s, "stop_sequence": str(n), "arrival_time": t}
    for n, s, t in [
        (10, "A", "06:40:00"),  # deliberately first: order must come from the sequence
        (1, "A", "06:00:00"),
        (2, "B", "06:10:00"),
        (3, "C", "06:20:00"),
        (9, "B2", "06:30:00"),
    ]
]
TRIPS = group_trips(ROWS, STOPS)


def bus(lon, minutes_since_start, **changes):
    return {
        "bus": "VAA1",
        "route_id": "R",
        "trip_id": "T",
        "lat": 3.10,
        "lon": lon,
        "timestamp": NOW,
        "started_at": NOW - minutes_since_start * 60,
        **changes,
    }


def test_stops_are_sorted_and_timed_from_the_start():
    assert [(s["stop_id"], s["seconds"]) for s in TRIPS["T"]] == [
        ("A", 0), ("B", 600), ("C", 1200), ("B2", 1800), ("A", 2400),
    ]


def test_bus_halfway_to_the_next_stop():
    arrivals, untracked = estimate_arrivals([bus(101.705, 5)], TRIPS, "B", NOW)
    assert (arrivals[0]["minutes"], arrivals[0]["stops_away"]) == (5, 1)
    assert untracked == 0


def test_same_place_outbound_and_returning():
    outbound, _ = estimate_arrivals([bus(101.715, 15)], TRIPS, "C", NOW)
    returning, _ = estimate_arrivals([bus(101.715, 25)], TRIPS, "C", NOW)
    assert outbound[0]["minutes"] == 5
    assert returning == []


def test_loop_stop_uses_the_visit_still_ahead():
    arrivals, _ = estimate_arrivals([bus(101.705, 5)], TRIPS, "A", NOW)
    assert arrivals[0]["minutes"] == 35
    assert arrivals[0]["stops_away"] == 4


def test_gps_age_is_subtracted():
    old = bus(101.705, 5, timestamp=NOW - 120, started_at=NOW - 120 - 300)
    arrivals, _ = estimate_arrivals([old], TRIPS, "B", NOW)
    assert arrivals[0]["minutes"] == 3


def test_buses_that_cannot_be_placed_are_counted():
    buses = [
        bus(101.705, 5, trip_id="not in timetable"),
        bus(101.705, 5, timestamp=NOW - 600),
        bus(101.90, 5),
    ]
    assert estimate_arrivals(buses, TRIPS, "B", NOW) == ([], 3)


def test_soonest_first():
    arrivals, _ = estimate_arrivals([bus(101.702, 2), bus(101.708, 8)], TRIPS, "B", NOW)
    assert [a["minutes"] for a in arrivals] == [2, 8]


def test_out_of_date_start_time_is_not_used_to_guess_direction():
    all_day = bus(101.715, 400)
    assert estimate_arrivals([all_day], TRIPS, "C", NOW) == ([], 1)


def test_out_of_date_start_time_is_fine_when_direction_is_clear():
    one_way = {"T": TRIPS["T"][:3]}
    arrivals, _ = estimate_arrivals([bus(101.715, 400)], one_way, "C", NOW)
    assert arrivals[0]["minutes"] == 5
