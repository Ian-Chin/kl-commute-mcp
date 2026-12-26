"""Estimate when live buses reach a stop.

The live feed only says where each bus is. So for each bus:
1. Find its place along its trip's list of stops.
2. Read from the timetable how long the trip takes from there to the target stop.
3. Subtract the age of the GPS reading.
"""

from collections import defaultdict

from geo import project_onto_segment

MAX_GPS_AGE = 5 * 60  # seconds: older positions are ignored
MAX_OFF_ROUTE_M = 1_000  # further than this from its route: position not trusted
SIMILAR_DISTANCE_M = 150  # places on the route this close to the best are all possible
MAX_SPREAD = 5 * 60  # seconds: possible places closer in time than this agree


def to_seconds(clock: str) -> int:
    """Turn '06:15:00' into seconds."""
    hours, minutes, seconds = map(int, clock.split(":"))
    return hours * 3600 + minutes * 60 + seconds


def group_trips(stop_times: list[dict], stops: dict[str, dict]) -> dict[str, list[dict]]:
    """Group timetable rows by trip, in stop order, timed from the trip's start."""
    rows_by_trip = defaultdict(list)
    for row in stop_times:
        rows_by_trip[row["trip_id"]].append(row)

    trips = {}
    for trip_id, rows in rows_by_trip.items():
        rows.sort(key=lambda row: int(row["stop_sequence"]))
        start = to_seconds(rows[0]["arrival_time"])
        trips[trip_id] = [
            {
                "stop_id": row["stop_id"],
                "seconds": to_seconds(row["arrival_time"]) - start,
                "lat": float(stops[row["stop_id"]]["stop_lat"]),
                "lon": float(stops[row["stop_id"]]["stop_lon"]),
            }
            for row in rows
        ]
    return trips


def trip_progress(bus: dict, trip_stops: list[dict]) -> float | None:
    """How many timetable seconds into its trip the bus is, or None if unclear."""
    places = []
    for start, end in zip(trip_stops, trip_stops[1:]):
        fraction, metres = project_onto_segment(bus["lat"], bus["lon"], start, end)
        seconds = start["seconds"] + fraction * (end["seconds"] - start["seconds"])
        places.append((metres, seconds))
    if not places:
        return None

    closest = min(metres for metres, _ in places)
    if closest > MAX_OFF_ROUTE_M:
        return None

    # Many routes go out and back along the same road, so one position can match
    # two parts of the trip. The time since departure tells them apart.
    possible = [s for metres, s in places if metres <= closest + SIMILAR_DISTANCE_M]
    if bus["started_at"] is not None:
        elapsed = bus["timestamp"] - bus["started_at"]
        # Some buses keep one trip ID all day, which makes the start time useless.
        if elapsed <= 2 * trip_stops[-1]["seconds"] + 30 * 60:
            return min(possible, key=lambda seconds: abs(seconds - elapsed))

    if max(possible) - min(possible) <= MAX_SPREAD:
        return min(places)[1]
    return None


def estimate_arrivals(
    buses: list[dict], trips: dict[str, list[dict]], stop_id: str, now: float
) -> tuple[list[dict], int]:
    """Return arrivals at a stop, soonest first, and how many buses can't be placed."""
    arrivals = []
    untracked = 0
    for bus in buses:
        trip_stops = trips.get(bus["trip_id"])
        gps_age = max(0, now - bus["timestamp"])
        progress = None
        if trip_stops and gps_age <= MAX_GPS_AGE:
            progress = trip_progress(bus, trip_stops)
        if progress is None:
            untracked += 1
            continue

        # First visit still ahead of the bus; a stop can appear twice on a loop.
        for stops_index, stop in enumerate(trip_stops):
            if stop["stop_id"] == stop_id and stop["seconds"] >= progress:
                wait = max(0, stop["seconds"] - progress - gps_age)
                arrivals.append(
                    {
                        "route_id": bus["route_id"],
                        "bus": bus["bus"],
                        "minutes": round(wait / 60),
                        "stops_away": sum(
                            progress < s["seconds"] for s in trip_stops[:stops_index]
                        )
                        + 1,
                        "gps_age_seconds": round(gps_age),
                    }
                )
                break
    arrivals.sort(key=lambda arrival: arrival["minutes"])
    return arrivals, untracked
