"""Decide whether to leave for the bus stop now."""

# Estimates for buses a few minutes away are usually within 2 minutes of the real
# arrival (see README), so aim to be at the stop that much early.
SAFETY_MINUTES = 2


def leave_advice(arrivals: list[dict], walk_minutes: float) -> dict:
    """Pick the first bus that can still be caught and say when to leave for it.

    'arrivals' must be sorted soonest first, as next_buses returns them.
    """
    catchable = [bus for bus in arrivals if bus["minutes"] >= walk_minutes]
    if not catchable:
        return {
            "decision": "no_catchable_live_bus",
            "leave_in_minutes": None,
            "might_miss_it": None,
            "bus": None,
            "backup_bus": None,
        }

    bus = catchable[0]
    spare = bus["minutes"] - walk_minutes
    leave_in = max(0, int(spare - SAFETY_MINUTES))
    return {
        "decision": "wait" if leave_in > 0 else "leave_now",
        "leave_in_minutes": leave_in,
        "might_miss_it": spare < SAFETY_MINUTES,
        "bus": bus,
        "backup_bus": catchable[1] if len(catchable) > 1 else None,
    }
