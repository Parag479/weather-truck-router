"""
Route polyline distance computation and ETA checkpoint sampling.
"""

from __future__ import annotations

import math
from datetime import datetime, timedelta, timezone
from typing import Any, Sequence

EARTH_RADIUS_MILES = 3958.7613
CM_PER_INCH = 2.54
MM_PER_INCH = 25.4


def haversine_miles(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Great-circle distance in miles between two (lat, lon) points."""
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lon2 - lon1)

    a = (
        math.sin(d_phi / 2.0) ** 2
        + math.cos(phi1) * math.cos(phi2) * (math.sin(d_lambda / 2.0) ** 2)
    )
    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(max(0.0, 1.0 - a)))
    return EARTH_RADIUS_MILES * c


def round_to_nearest_utc_hour(dt: datetime) -> str:
    """
    Round a datetime to the nearest UTC hour formatted as 'YYYY-MM-DDTHH:00'
    to match Open-Meteo hourly timestamps.
    """
    utc_dt = dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)
    rounded = (utc_dt + timedelta(minutes=30)).replace(minute=0, second=0, microsecond=0)
    return rounded.strftime("%Y-%m-%dT%H:00")


def sample_route_checkpoints(
    coordinates: Sequence[Sequence[float]],
    total_miles: float,
    travel_time_seconds: float,
    departure_dt: datetime,
    interval_miles: int,
) -> list[dict[str, Any]]:
    """
    Sample checkpoints every `interval_miles` along a route polyline ([lon, lat])
    from mile 0 to `total_miles`, calculating interpolated coordinates and ETA.
    """
    if not coordinates:
        return []
    if interval_miles not in (10, 25, 50):
        raise ValueError("interval_miles must be 10, 25, or 50.")

    utc_depart = (
        departure_dt.replace(tzinfo=timezone.utc)
        if departure_dt.tzinfo is None
        else departure_dt.astimezone(timezone.utc)
    )

    if len(coordinates) == 1 or total_miles <= 0:
        lon, lat = float(coordinates[0][0]), float(coordinates[0][1])
        return [
            {
                "index": 0,
                "lat": round(lat, 6),
                "lon": round(lon, 6),
                "distance_miles": 0.0,
                "eta_seconds": 0.0,
                "eta": utc_depart.isoformat(),
                "eta_hour_utc": round_to_nearest_utc_hour(utc_depart),
            }
        ]

    # Compute cumulative haversine distance along polyline
    cum_raw = [0.0]
    for i in range(1, len(coordinates)):
        lon1, lat1 = float(coordinates[i - 1][0]), float(coordinates[i - 1][1])
        lon2, lat2 = float(coordinates[i][0]), float(coordinates[i][1])
        cum_raw.append(cum_raw[-1] + haversine_miles(lat1, lon1, lat2, lon2))

    raw_total = cum_raw[-1]
    if raw_total <= 0:
        cum_scaled = [0.0] * len(coordinates)
        cum_scaled[-1] = float(total_miles)
    else:
        scale = float(total_miles) / raw_total
        cum_scaled = [d * scale for d in cum_raw]

    # Build target distances: 0, interval, 2*interval, ..., and final destination
    targets: list[float] = [0.0]
    current = float(interval_miles)
    while current < total_miles - 0.05:
        targets.append(current)
        current += float(interval_miles)
    if total_miles > 0.05:
        targets.append(float(total_miles))

    checkpoints: list[dict[str, Any]] = []
    seg_idx = 0
    num_coords = len(coordinates)

    for idx, target_d in enumerate(targets):
        while seg_idx < num_coords - 2 and cum_scaled[seg_idx + 1] < target_d:
            seg_idx += 1

        d0 = cum_scaled[seg_idx]
        d1 = cum_scaled[seg_idx + 1]
        lon0, lat0 = float(coordinates[seg_idx][0]), float(coordinates[seg_idx][1])
        lon1, lat1 = float(coordinates[seg_idx + 1][0]), float(coordinates[seg_idx + 1][1])

        if d1 <= d0:
            frac = 0.0
        else:
            frac = max(0.0, min(1.0, (target_d - d0) / (d1 - d0)))

        lat = lat0 + frac * (lat1 - lat0)
        lon = lon0 + frac * (lon1 - lon0)
        eta_seconds = (target_d / total_miles) * float(travel_time_seconds)
        eta_dt = utc_depart + timedelta(seconds=eta_seconds)

        checkpoints.append(
            {
                "index": idx,
                "lat": round(lat, 6),
                "lon": round(lon, 6),
                "distance_miles": round(target_d, 2),
                "eta_seconds": round(eta_seconds, 1),
                "eta": eta_dt.isoformat(),
                "eta_hour_utc": round_to_nearest_utc_hour(eta_dt),
            }
        )

    return checkpoints
