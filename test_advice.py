import pytest
from mcp.server.mcpserver.exceptions import ToolError

import server
from advice import leave_advice


def buses(*minutes):
    return [{"route": "300", "minutes": m} for m in minutes]


def test_wait_when_there_is_time_to_spare():
    result = leave_advice(buses(12), walk_minutes=5)
    assert (result["decision"], result["leave_in_minutes"]) == ("wait", 5)
    assert result["might_miss_it"] is False


def test_leave_now_with_just_enough_time():
    result = leave_advice(buses(7), walk_minutes=5)
    assert (result["decision"], result["might_miss_it"]) == ("leave_now", False)


def test_tight_bus_is_flagged_and_has_a_backup():
    result = leave_advice(buses(5, 20), walk_minutes=5)
    assert (result["decision"], result["might_miss_it"]) == ("leave_now", True)
    assert result["backup_bus"]["minutes"] == 20


def test_bus_that_comes_too_soon_is_skipped():
    assert leave_advice(buses(2, 15), walk_minutes=5)["bus"]["minutes"] == 15


def test_no_catchable_bus():
    for arrivals in (buses(), buses(2)):
        result = leave_advice(arrivals, walk_minutes=5)
        assert result["decision"] == "no_catchable_live_bus"


@pytest.fixture
def fake_data(monkeypatch):
    stop = {
        "stop": "KLCC",
        "routes_serving_stop": ["300", "302"],
        "arrivals": [{"route": "302", "minutes": 8}, {"route": "300", "minutes": 20}],
        "untracked_buses": 1,
    }
    monkeypatch.setattr(server, "next_buses", lambda stop_id, limit: stop)
    monkeypatch.setattr(server, "storm_warning", lambda: {"warnings": ["storm"]})


def test_tool_combines_buses_and_weather(fake_data):
    result = server.should_i_leave_now("1", 5)
    assert result["bus"]["route"] == "302"
    assert result["storm_warnings"] == ["storm"]


def test_tool_can_be_limited_to_one_route(fake_data):
    assert server.should_i_leave_now("1", 5, "300")["bus"]["route"] == "300"
    with pytest.raises(ToolError, match="302"):
        server.should_i_leave_now("1", 5, "999")


def test_negative_walk_is_rejected(fake_data):
    with pytest.raises(ToolError, match="walk_minutes"):
        server.should_i_leave_now("1", -1)


def test_bus_answer_survives_a_weather_outage(fake_data, monkeypatch):
    def broken():
        raise ToolError("down")

    monkeypatch.setattr(server, "storm_warning", broken)
    result = server.should_i_leave_now("1", 5)
    assert (result["decision"], result["leave_in_minutes"]) == ("wait", 1)
    assert result["storm_warnings"] is None
