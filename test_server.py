import httpx
import pytest
from mcp.server.mcpserver.exceptions import ToolError

import server
from geo import distance_m
from server import nearest_stops, trip_start

STOPS = [
    {"stop_id": "far", "stop_name": "Far", "stop_desc": "", "stop_lat": "3.20", "stop_lon": "101.70"},
    {"stop_id": "near", "stop_name": "Near", "stop_desc": "", "stop_lat": "3.11", "stop_lon": "101.70"},
    {"stop_id": "here", "stop_name": "Here", "stop_desc": "", "stop_lat": "3.10", "stop_lon": "101.70"},
]


def test_same_point_is_zero_metres():
    assert distance_m(3.1, 101.7, 3.1, 101.7) == 0


def test_one_degree_of_latitude_is_about_111_km():
    assert distance_m(3, 101.7, 4, 101.7) == pytest.approx(111_195, rel=0.001)


def test_closest_stop_comes_first():
    result = nearest_stops(STOPS, 3.10, 101.70, limit=3)
    assert [stop["stop_id"] for stop in result] == ["here", "near", "far"]


def test_limit_is_respected():
    assert len(nearest_stops(STOPS, 3.10, 101.70, limit=2)) == 2


def test_result_includes_stop_coordinates():
    [stop] = nearest_stops(STOPS, 3.11, 101.70, limit=1)
    assert (stop["stop_id"], stop["lat"], stop["lon"]) == ("near", 3.11, 101.70)


def test_trip_start_uses_malaysian_time():
    assert trip_start("20261226", "08:00:00") == 1798243200  # midnight UTC


def test_trip_start_accepts_hours_past_midnight():
    one_hour = trip_start("20261226", "25:00:00") - trip_start("20261227", "00:00:00")
    assert one_hour == 3600


def test_trip_start_missing():
    assert trip_start("", "") is None


def test_download_is_reused_until_too_old(monkeypatch):
    calls = []
    monkeypatch.setattr(server, "_cache", {})
    monkeypatch.setattr(server, "download", lambda url: calls.append(url) or b"feed")
    assert server.cached_download("a", 30) == server.cached_download("a", 30) == b"feed"
    assert calls == ["a"]
    server.cached_download("b", 30)
    server.cached_download("a", -1)
    assert calls == ["a", "b", "a"]


def test_rate_limit_gives_a_readable_error(monkeypatch):
    reply = httpx.Response(429, request=httpx.Request("GET", "https://example.test"))
    monkeypatch.setattr(httpx, "get", lambda *args, **kwargs: reply)
    with pytest.raises(ToolError, match="rate limit"):
        server.download("https://example.test")
