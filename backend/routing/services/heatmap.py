"""
Builds pre-computed 0-48 hour corridor weather risk heatmap data from fetched
Open-Meteo forecasts so client-side slider scrubbing makes zero API calls.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any, Sequence

from routing.risk import classify_checkpoint


def _floor_utc_hour(dt: datetime) -> datetime:
    utc_dt = dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)
    return utc_dt.replace(minute=0, second=0, microsecond=0)


def deduplicate_corridor_points(
    points: Sequence[tuple[float, float]],
    grid_degrees: float = 0.15,
) -> list[tuple[float, float]]:
    """
    Deduplicate corridor coordinates onto a ~10-mile spatial grid so overlapping
    routes near origin/destination do not artificially stack heatmap density.
    """
    deduped: list[tuple[float, float]] = []
    seen_cells: set[tuple[int, int]] = set()
    for lat, lon in points:
        cell = (round(float(lat) / grid_degrees), round(float(lon) / grid_degrees))
        if cell in seen_cells:
            continue
        seen_cells.add(cell)
        deduped.append((round(float(lat), 5), round(float(lon), 5)))
    return deduped


def build_corridor_heatmap(
    corridor_points: Sequence[tuple[float, float]],
    forecast_by_coord: dict[tuple[float, float], dict[str, dict[str, float | None]]],
    coord_key_fn,
    departure_dt: datetime,
    load_weight_lb: float,
    max_hours: int = 48,
) -> dict[str, Any]:
    """
    Build a 0..max_hours hourly risk matrix for deduplicated corridor points.
    Missing hours/fields yield 'unknown' (never 'Low').
    """
    base_dt = _floor_utc_hour(departure_dt)
    hour_strings = [
        (base_dt + timedelta(hours=h)).strftime("%Y-%m-%dT%H:00")
        for h in range(max_hours + 1)
    ]

    grid_points = deduplicate_corridor_points(corridor_points)
    heatmap_points: list[dict[str, Any]] = []

    for lat, lon in grid_points:
        key = coord_key_fn(lat, lon)
        hour_map = forecast_by_coord.get(key) or {}
        risks: list[str] = []
        for hour_str in hour_strings:
            weather = hour_map.get(hour_str)
            if weather is None:
                risk = classify_checkpoint(None, None, None, load_weight_lb)["overall_risk"]
            else:
                risk = classify_checkpoint(
                    wind_mph=weather.get("wind_mph"),
                    rain_in_hr=weather.get("rain_in_hr"),
                    snow_in_hr=weather.get("snow_in_hr"),
                    load_lb=load_weight_lb,
                )["overall_risk"]
            risks.append(risk)

        heatmap_points.append(
            {
                "lat": round(lat, 4),
                "lon": round(lon, 4),
                "risks": risks,
            }
        )

    return {
        "base_time_utc": base_dt.isoformat(),
        "max_hour": max_hours,
        "points": heatmap_points,
    }
