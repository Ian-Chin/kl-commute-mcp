from measure_accuracy import compare, group_readings

# Four stops going east, one every 10 minutes.
TRIPS = {
    "T": [
        {"stop_id": s, "seconds": n * 600, "lat": 3.10, "lon": 101.70 + n / 100}
        for n, s in enumerate("ABCD")
    ]
}


def readings(lons):
    """One reading per 5 minutes, starting when the trip starts."""
    return [
        {
            "bus": "VAA1",
            "route_id": "R",
            "trip_id": "T",
            "started_at": 1_000_000,
            "timestamp": 1_000_000 + n * 300,
            "lat": 3.10,
            "lon": lon,
        }
        for n, lon in enumerate(lons)
    ]


def test_bus_on_schedule_has_no_error():
    on_time = readings([101.700, 101.705, 101.710, 101.715])
    # Only B has readings on both sides of the pass.
    assert compare([on_time], TRIPS) == [("VAA1", 10, 10), ("VAA1", 5, 5)]


def test_bus_going_the_other_way_is_not_a_pass():
    backwards = readings([101.715, 101.710, 101.705, 101.700])
    assert compare([backwards], TRIPS) == []


def test_repeated_readings_are_counted_once():
    snapshot = readings([101.700, 101.705])
    assert group_readings([snapshot, snapshot[::-1]]) == [snapshot]
