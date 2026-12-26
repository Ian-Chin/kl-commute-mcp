"""Measure how close next_buses estimates are to when buses really pass a stop.

    python measure_accuracy.py record    Save live positions for 13 minutes, then score
    python measure_accuracy.py score     Score the positions already saved

A bus counts as passing a stop at its GPS reading closest to the stop, if that is
within 80 m and the bus was heading the way its trip does. Every earlier reading of
the same bus is then turned into an estimate and compared with that real time.

Score a recording on the day it was made: trip IDs can change with the timetable.
"""

import math
import statistics
import sys
import time
from collections import defaultdict
from pathlib import Path

from arrivals import estimate_arrivals, group_trips
from geo import distance_m
from server import LIVE_URL, ToolError, download, load_table, parse_live_buses

RECORDINGS = Path(__file__).parent / "recordings"
RECORD_MINUTES = 13
SECONDS_BETWEEN_READINGS = 30  # the API limits requests
AT_STOP_M = 80
MIN_READINGS = 4
BANDS = [(0, 3), (3, 6), (6, 10)]  # real minutes until arrival


def record(folder: Path) -> None:
    folder.mkdir(exist_ok=True)
    end = time.time() + RECORD_MINUTES * 60
    while time.time() < end:
        try:
            (folder / f"{int(time.time())}.pb").write_bytes(download(LIVE_URL))
        except ToolError as error:
            print(error)
        time.sleep(SECONDS_BETWEEN_READINGS)


def group_readings(snapshots: list[list[dict]]) -> list[list[dict]]:
    """Collect each bus's readings on one trip, oldest first, without repeats."""
    tracks = defaultdict(dict)
    for buses in snapshots:
        for bus in buses:
            key = (bus["bus"], bus["trip_id"], bus["started_at"])
            tracks[key][bus["timestamp"]] = bus
    return [[track[t] for t in sorted(track)] for track in tracks.values()]


def same_direction(start: dict, end: dict, before: dict, after: dict) -> bool:
    """Whether before->after points within 60 degrees of start->end."""
    ax, ay = end["lon"] - start["lon"], end["lat"] - start["lat"]
    bx, by = after["lon"] - before["lon"], after["lat"] - before["lat"]
    lengths = math.hypot(ax, ay) * math.hypot(bx, by)
    return lengths > 0 and (ax * bx + ay * by) / lengths >= 0.5


def passing_index(readings: list[dict], trip_stops: list[dict], index: int) -> int | None:
    """Which reading shows the bus passing this stop, or None if it can't be told."""
    stop = trip_stops[index]
    if sum(s["stop_id"] == stop["stop_id"] for s in trip_stops) > 1:
        return None  # visited twice on a loop, so the real visit is ambiguous

    metres = [distance_m(r["lat"], r["lon"], stop["lat"], stop["lon"]) for r in readings]
    closest = metres.index(min(metres))
    if metres[closest] > AT_STOP_M or closest in (0, len(readings) - 1):
        return None

    previous_stop = trip_stops[max(0, index - 1)]
    next_stop = trip_stops[min(len(trip_stops) - 1, index + 1)]
    if not same_direction(
        previous_stop, next_stop, readings[closest - 1], readings[closest + 1]
    ):
        return None  # probably passing on the other side of the road
    return closest


def compare(
    tracks: list[list[dict]], trips: dict[str, list[dict]]
) -> list[tuple[str, float, float | None]]:
    """Return (bus, real minutes, estimated minutes or None) for every estimate."""
    results = []
    for readings in tracks:
        trip_stops = trips.get(readings[0]["trip_id"])
        if not trip_stops or len(readings) < MIN_READINGS:
            continue
        for index, stop in enumerate(trip_stops):
            passed = passing_index(readings, trip_stops, index)
            if passed is None:
                continue
            for reading in readings[:passed]:
                now = reading["timestamp"]
                arrivals, _ = estimate_arrivals([reading], trips, stop["stop_id"], now)
                real = (readings[passed]["timestamp"] - now) / 60
                estimate = arrivals[0]["minutes"] if arrivals else None
                results.append((reading["bus"], real, estimate))
    return results


def score(folder: Path) -> None:
    files = sorted(folder.glob("*.pb"))
    if not files:
        sys.exit("No recordings yet. Run: python measure_accuracy.py record")

    stops = {stop["stop_id"]: stop for stop in load_table("stops")}
    trips = group_trips(load_table("stop_times"), stops)
    tracks = group_readings([parse_live_buses(f.read_bytes()) for f in files])
    results = compare(tracks, trips)

    print(f"{len(files)} snapshots, {len({bus for bus, _, _ in results})} buses scored")
    for low, high in BANDS:
        band = [(real, est) for _, real, est in results if low < real <= high]
        errors = [abs(est - real) for real, est in band if est is not None]
        if not errors:
            print(f"{low}-{high} min: not enough data")
            continue
        within_2 = sum(error <= 2 for error in errors) / len(errors)
        print(
            f"{low}-{high} min: median error {statistics.median(errors):.1f} min, "
            f"{within_2:.0%} within 2 min, "
            f"{1 - len(errors) / len(band):.0%} without an estimate ({len(band)} checks)"
        )


if __name__ == "__main__":
    if sys.argv[1:] == ["record"]:
        record(RECORDINGS)
    elif sys.argv[1:] != ["score"]:
        sys.exit(__doc__)
    score(RECORDINGS)
