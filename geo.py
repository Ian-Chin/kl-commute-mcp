"""Distance maths."""

import math

EARTH_RADIUS_M = 6_371_000


def distance_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Straight-line distance in metres between two coordinates (haversine)."""
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = phi2 - phi1
    dlambda = math.radians(lon2 - lon1)
    a = (
        math.sin(dphi / 2) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    )
    return 2 * EARTH_RADIUS_M * math.asin(math.sqrt(a))


def project_onto_segment(
    lat: float, lon: float, start: dict, end: dict
) -> tuple[float, float]:
    """Find where a point sits along the straight line from start to end.

    Returns (fraction, metres): fraction is 0 at start and 1 at end, and metres is
    how far the point is from the line. Treats the area as flat, which is fine at
    city scale.
    """
    metres_per_degree = math.radians(1) * EARTH_RADIUS_M
    lon_scale = metres_per_degree * math.cos(math.radians(lat))
    end_x = (end["lon"] - start["lon"]) * lon_scale
    end_y = (end["lat"] - start["lat"]) * metres_per_degree
    x = (lon - start["lon"]) * lon_scale
    y = (lat - start["lat"]) * metres_per_degree

    length_squared = end_x**2 + end_y**2
    fraction = 0.0
    if length_squared > 0:
        fraction = max(0.0, min(1.0, (x * end_x + y * end_y) / length_squared))
    return fraction, math.hypot(x - fraction * end_x, y - fraction * end_y)
