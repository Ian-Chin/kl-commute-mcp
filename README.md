# KL Commute MCP

[![Tests](https://github.com/Ian-Chin/kl-commute-mcp/actions/workflows/tests.yml/badge.svg)](https://github.com/Ian-Chin/kl-commute-mcp/actions/workflows/tests.yml)

![Claude Code is asked whether to leave for the KL38 Coliseum bus stop. It checks live buses and answers: leave now for the 202, about 6 minutes away, with a storm warning for nearby areas](docs/demo.gif)

*A real Claude Code session with live data, recorded on 26 December 2026.*

An MCP server that lets Claude answer questions about Rapid KL buses and
storm warnings, using Malaysia's open data API directly.

## Tools

| Tool | What it does |
| --- | --- |
| `find_stops(lat, lon, limit)` | Nearest bus stops, closest first |
| `live_buses(route_id)` | Live GPS positions of buses on one route |
| `next_buses(stop_id, limit)` | Estimated arrivals at one stop, soonest first |
| `storm_warning()` | MET Malaysia warnings for KL, Selangor and Putrajaya |
| `should_i_leave_now(stop_id, walk_minutes, route)` | Leave now or wait, combining buses and warnings |

## Setup (Windows, Python 3.10+)

Run these in PowerShell, from this folder:

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
claude mcp add --scope user kl-commute -- "$PWD\.venv\Scripts\python.exe" "$PWD\server.py"
```

Then open a new Claude Code session and ask: "Which bus stops are nearest to KLCC?"

## Tests

```powershell
.\.venv\Scripts\python -m pytest
```

## How arrivals are estimated

The live feed has GPS positions but no arrival times, so `next_buses` works them out:

1. Place the bus on its trip by finding the closest stretch between two stops.
2. If the route uses the same road in both directions, use the time since
   departure to tell which direction the bus is on.
3. Read from the timetable how long the trip takes from there to your stop.
4. Subtract the age of the GPS reading.

A bus is reported as untracked instead of guessed at when its trip is missing from
the timetable, its GPS is over 5 minutes old, it is over 1 km from its route, or
its direction is unclear because its departure time is out of date.

`should_i_leave_now` picks the first bus you can still reach and aims to get you to
the stop 2 minutes early, to allow for errors in the estimate.

### Accuracy

Checked against 13 minutes of recorded live positions (59 buses, Saturday
afternoon, 26 December 2026), comparing each estimate with when the bus passed the stop:

| Bus really arrived in | Typical (median) error | Within 2 minutes |
| --- | --- | --- |
| 0-3 min | 0.5 min | 95% |
| 3-6 min | 1.5 min | 74% |
| 6-10 min | 2.3 min | 45% |

In 10% of checks the bus was coming but had no estimate, mostly because it was
untracked. Weekday rush hour and waits over 10 minutes have not been checked.

To measure it yourself (takes 13 minutes, best in the daytime when buses are running):

```powershell
.\.venv\Scripts\python measure_accuracy.py record
```

## Limitations

- Arrivals assume timetable pace, so traffic jams make them too optimistic.
- Storm warnings cover whole districts, not single stops, and sea warnings are skipped.
- Only buses already on a trip are seen, not ones yet to depart.
- Covers the `rapid-bus-kl` feed only: no MRT feeder buses or trains yet.
- Distances are straight lines, not walking distance.

## Similar project

[mcp-malaysiatransit](https://github.com/hithereiamaliff/mcp-malaysiatransit) covers
far more: many cities, trains, ferries, fares and journey planning. Use it if you need
those. This project is a small, separate implementation focused on one question,
"should I leave now?". It combines bus arrivals with storm warnings, reads the
government data directly, and publishes how accurate its estimates are.

## Licence

Code: [MIT](LICENSE). Data: [data.gov.my](https://developer.data.gov.my/).
