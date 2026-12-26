"""KL commute MCP server: Rapid KL buses and storm warnings from data.gov.my."""

import csv
import io
import json
import time
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx
from google.transit import gtfs_realtime_pb2
from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from advice import leave_advice
from arrivals import estimate_arrivals, group_trips
from geo import distance_m
from weather import klang_valley_warnings

mcp = MCPServer("kl-commute")

API = "https://api.data.gov.my"
LIVE_URL = f"{API}/gtfs-realtime/vehicle-position/prasarana?category=rapid-bus-kl"
WARNING_URL = f"{API}/weather/warning/?limit=100"
STATIC_URL = f"{API}/gtfs-static/prasarana?category=rapid-bus-kl"

STATIC_FILE = Path(__file__).parent / "data" / "rapid-bus-kl.zip"
ONE_DAY = 24 * 60 * 60
LIVE_CACHE_SECONDS = 30
WARNING_CACHE_SECONDS = 5 * 60
_cache = {}  # url -> (when it was fetched, content)
MALAYSIA_TIME = timezone(timedelta(hours=8))


def download(url: str) -> bytes:
    # ToolError messages reach Claude; other exceptions are hidden from it.
    try:
        response = httpx.get(url, timeout=60, follow_redirects=True)
        response.raise_for_status()
    except httpx.HTTPStatusError as error:
        if error.response.status_code == 429:
            raise ToolError("data.gov.my rate limit hit. Try again in a minute.")
        raise ToolError(f"data.gov.my returned error {error.response.status_code}.")
    except httpx.HTTPError:
        raise ToolError("Could not reach data.gov.my. Check the internet connection.")
    return response.content


def cached_download(url: str, max_age: float) -> bytes:
    """Reuse a recent download, because the API limits requests."""
    if url in _cache:
        fetched_at, content = _cache[url]
        if time.monotonic() - fetched_at <= max_age:
            return content
    content = download(url)
    _cache[url] = (time.monotonic(), content)
    return content


def load_table(name: str) -> list[dict]:
    """Read one table from the timetable zip, downloading it at most once a day."""
    is_fresh = (
        STATIC_FILE.exists() and time.time() - STATIC_FILE.stat().st_mtime < ONE_DAY
    )
    if not is_fresh:
        content = download(STATIC_URL)
        STATIC_FILE.parent.mkdir(exist_ok=True)
        STATIC_FILE.write_bytes(content)

    with zipfile.ZipFile(STATIC_FILE) as archive, archive.open(f"{name}.txt") as raw:
        return list(csv.DictReader(io.TextIOWrapper(raw, "utf-8-sig")))


def load_live_buses() -> list[dict]:
    return parse_live_buses(cached_download(LIVE_URL, LIVE_CACHE_SECONDS))


def parse_live_buses(content: bytes) -> list[dict]:
    """Turn each bus in a live feed into a plain dictionary."""
    feed = gtfs_realtime_pb2.FeedMessage()
    feed.ParseFromString(content)
    return [
        {
            "bus": e.vehicle.vehicle.id,
            "route_id": e.vehicle.trip.route_id,
            "trip_id": e.vehicle.trip.trip_id,
            "started_at": trip_start(
                e.vehicle.trip.start_date, e.vehicle.trip.start_time
            ),
            "lat": e.vehicle.position.latitude,
            "lon": e.vehicle.position.longitude,
            "timestamp": e.vehicle.timestamp,
        }
        for e in feed.entity
    ]


def trip_start(start_date: str, start_time: str) -> float | None:
    """Turn '20261226' and '15:06:31' (Malaysian time) into a Unix timestamp."""
    try:
        day = datetime.strptime(start_date, "%Y%m%d").replace(tzinfo=MALAYSIA_TIME)
        hours, minutes, seconds = map(int, start_time.split(":"))
    except ValueError:
        return None
    # GTFS hours can pass 24 for trips after midnight, so add rather than parse.
    return (
        day + timedelta(hours=hours, minutes=minutes, seconds=seconds)
    ).timestamp()


def nearest_stops(stops: list[dict], lat: float, lon: float, limit: int) -> list[dict]:
    """Return the closest stops first."""
    results = [
        {
            "stop_id": stop["stop_id"],
            "name": stop["stop_name"],
            "description": stop["stop_desc"],
            "lat": float(stop["stop_lat"]),
            "lon": float(stop["stop_lon"]),
            "distance_m": round(
                distance_m(lat, lon, float(stop["stop_lat"]), float(stop["stop_lon"]))
            ),
        }
        for stop in stops
    ]
    results.sort(key=lambda stop: stop["distance_m"])
    return results[:limit]


@mcp.tool()
def live_buses(route_id: str) -> list[dict]:
    """Live positions of Rapid KL buses on one route, e.g. route_id 'U7720'."""
    return [
        {key: bus[key] for key in ("bus", "lat", "lon", "timestamp")}
        for bus in load_live_buses()
        if bus["route_id"] == route_id
    ]


@mcp.tool()
def find_stops(lat: float, lon: float, limit: int = 5) -> list[dict]:
    """Nearest Rapid KL bus stops to a location, closest first.

    Distances are straight-line metres, not walking distance.
    For a place name such as 'KLCC', work out its coordinates first.
    """
    return nearest_stops(load_table("stops"), lat, lon, limit)


@mcp.tool()
def next_buses(stop_id: str, limit: int = 5) -> dict:
    """Estimated arrivals of live Rapid KL buses at one stop, soonest first.

    Get stop_id from find_stops. These are estimates from GPS and timetable pace,
    not official arrival times. An empty 'arrivals' list means no live bus could be
    placed on its way to this stop, not that no bus is coming.
    'untracked_buses' counts live buses on this stop's routes that could not be
    placed, so they may or may not be coming.
    """
    stops = {stop["stop_id"]: stop for stop in load_table("stops")}
    if stop_id not in stops:
        raise ToolError(f"Unknown stop_id '{stop_id}'. Use find_stops to get one.")

    trips = group_trips(load_table("stop_times"), stops)
    trip_routes = {trip["trip_id"]: trip["route_id"] for trip in load_table("trips")}
    routes = {route["route_id"]: route for route in load_table("routes")}
    stop_routes = {
        trip_routes[trip_id]
        for trip_id, trip_stops in trips.items()
        if any(stop["stop_id"] == stop_id for stop in trip_stops)
    }
    buses = [bus for bus in load_live_buses() if bus["route_id"] in stop_routes]

    arrivals, untracked = estimate_arrivals(buses, trips, stop_id, time.time())
    return {
        "stop": stops[stop_id]["stop_name"],
        "routes_serving_stop": sorted(
            routes[route_id]["route_short_name"] for route_id in stop_routes
        ),
        "arrivals": [
            {
                "route": routes[arrival["route_id"]]["route_short_name"],
                "route_name": routes[arrival["route_id"]]["route_long_name"],
                **arrival,
            }
            for arrival in arrivals[:limit]
        ],
        "untracked_buses": untracked,
    }


@mcp.tool()
def storm_warning() -> dict:
    """Current and upcoming MET Malaysia weather warnings for the Klang Valley.

    Covers Kuala Lumpur, Selangor and Putrajaya on land; sea warnings are left out.
    Check 'areas' before saying a place is affected: a warning may cover only the
    Selangor districts named in brackets, and not Kuala Lumpur.
    An empty 'warnings' list means no official warning, not that it will stay dry.
    Times are Malaysian time.
    """
    warnings = json.loads(cached_download(WARNING_URL, WARNING_CACHE_SECONDS))
    now = datetime.now(MALAYSIA_TIME).replace(tzinfo=None)
    return {
        "checked_at": now.isoformat(timespec="seconds"),
        "warnings": klang_valley_warnings(warnings, now),
    }


@mcp.tool()
def should_i_leave_now(
    stop_id: str, walk_minutes: float, route: str | None = None
) -> dict:
    """Whether to leave for a bus stop now or wait, with storm warnings.

    Get stop_id from find_stops, and ask the user how long they take to walk there.
    Set route (e.g. '300') if only one route is useful; otherwise any bus counts, so
    check that the chosen route goes where the user wants.

    'no_catchable_live_bus' means no live bus could be matched, not that none is
    coming. The decision is about the bus only: mention a storm warning if its
    'areas' cover the stop. 'storm_warnings' is null if the weather check failed.
    """
    if not 0 <= walk_minutes < float("inf"):
        raise ToolError("walk_minutes must be 0 or more.")

    stop = next_buses(stop_id, limit=100)
    arrivals = stop["arrivals"]
    if route is not None:
        if route not in stop["routes_serving_stop"]:
            served = ", ".join(stop["routes_serving_stop"])
            raise ToolError(f"Route {route} does not serve this stop. It has: {served}.")
        arrivals = [bus for bus in arrivals if bus["route"] == route]

    # A weather outage should not hide the bus answer.
    try:
        storms = storm_warning()["warnings"]
    except ToolError:
        storms = None

    return {
        "stop": stop["stop"],
        **leave_advice(arrivals, walk_minutes),
        "untracked_buses": stop["untracked_buses"],
        "storm_warnings": storms,
    }


if __name__ == "__main__":
    mcp.run()
