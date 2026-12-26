"""Distance and delivery ETA calculation helpers."""

from __future__ import annotations

import math

EARTH_RADIUS_KM = 6371.0
DEFAULT_TRAVEL_SPEED_KMH = 20.0
DEFAULT_FALLBACK_TRAVEL_MINUTES = 15


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Great-circle distance between two GPS coordinates in kilometers."""
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lng2 - lng1)

    a = (
        math.sin(dphi / 2.0) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2.0) ** 2
    )
    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(max(0.0, 1.0 - a)))
    return EARTH_RADIUS_KM * c


def estimate_travel_minutes(
    distance_km: float,
    *,
    speed_kmh: float = DEFAULT_TRAVEL_SPEED_KMH,
) -> int:
    """Convert distance in km to estimated delivery travel time in minutes."""
    travel = (max(0.0, distance_km) / speed_kmh) * 60.0 + 5.0
    return int(max(5, round(travel)))


def estimate_delivery_eta(
    prep_minutes: int,
    restaurant_lat: float,
    restaurant_lng: float,
    user_lat: float | None,
    user_lng: float | None,
) -> tuple[int, float | None]:
    """Calculate total delivery ETA = prep_minutes + distance-based travel time.

    Returns (eta_minutes, distance_km). If user coordinates are unavailable,
    uses a conservative fallback travel estimate and returns distance_km=None.
    """
    if user_lat is None or user_lng is None:
        return int(prep_minutes) + DEFAULT_FALLBACK_TRAVEL_MINUTES, None

    distance = round(haversine_km(restaurant_lat, restaurant_lng, user_lat, user_lng), 2)
    travel = estimate_travel_minutes(distance)
    return int(prep_minutes) + travel, distance
