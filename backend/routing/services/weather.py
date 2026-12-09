"""
Open-Meteo hourly weather forecast client (wind in mph, rain & snow in inches).
"""

from __future__ import annotations

import time
from typing import Any, Sequence

import requests

OPEN_METEO_FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
CM_PER_INCH = 2.54
MM_PER_INCH = 25.4
BATCH_SIZE = 50
CACHE_TTL_SECONDS = 1800

_FORECAST_CACHE: dict[tuple[float, float, int], tuple[float, dict[str, dict[str, float | None]]]] = {}


class OpenMeteoUpstreamError(Exception):
    """Raised when Open-Meteo API fails or returns malformed data."""


def _convert_snow_to_inch(value: float | None, unit: str | None) -> float | None:
    if value is None:
        return None
    val = float(value)
    normalized = (unit or "cm").strip().lower()
    if normalized in ("inch", "in", "inches"):
        return val
    if normalized == "mm":
        return val / MM_PER_INCH
    # Open-Meteo snowfall defaults to cm even when precipitation_unit=inch
    return val / CM_PER_INCH


def _parse_location_forecast(item: dict[str, Any]) -> dict[str, dict[str, float | None]]:
    """
    Convert a single Open-Meteo location forecast object into a map:
    { 'YYYY-MM-DDTHH:00': {'wind_mph': ..., 'rain_in_hr': ..., 'snow_in_hr': ...} }
    """
    hourly = item.get("hourly") or {}
    units = item.get("hourly_units") or {}
    times = hourly.get("time") or []
    winds = hourly.get("wind_speed_10m") or []
    rains = hourly.get("rain") or []
    snows = hourly.get("snowfall") or []
    snow_unit = units.get("snowfall")

    hour_map: dict[str, dict[str, float | None]] = {}
    for idx, timestamp in enumerate(times):
        wind_val = winds[idx] if idx < len(winds) else None
        rain_val = rains[idx] if idx < len(rains) else None
        snow_val = snows[idx] if idx < len(snows) else None

        hour_map[str(timestamp)] = {
            "wind_mph": round(float(wind_val), 2) if wind_val is not None else None,
            "rain_in_hr": round(float(rain_val), 3) if rain_val is not None else None,
            "snow_in_hr": (
                round(_convert_snow_to_inch(snow_val, snow_unit), 3)
                if snow_val is not None
                else None
            ),
        }
    return hour_map


def fetch_hourly_forecasts(
    points: Sequence[tuple[float, float]],
    forecast_days: int = 4,
    timeout: int = 20,
) -> list[dict[str, dict[str, float | None]]]:
    """
    Fetch hourly Open-Meteo forecasts (wind_speed_10m in mph, rain & snowfall in inch)
    for a sequence of (lat, lon) tuples, with a 30-minute in-memory TTL cache.
    """
    if not points:
        return []

    now = time.monotonic()
    cached_results: dict[int, dict[str, dict[str, float | None]]] = {}
    missing_indices: list[int] = []
    missing_points: list[tuple[float, float]] = []

    for idx, (lat, lon) in enumerate(points):
        cache_key = (round(float(lat), 2), round(float(lon), 2), int(forecast_days))
        entry = _FORECAST_CACHE.get(cache_key)
        if entry and (now - entry[0]) < CACHE_TTL_SECONDS:
            cached_results[idx] = entry[1]
        else:
            missing_indices.append(idx)
            missing_points.append((float(lat), float(lon)))

    fetched: list[dict[str, dict[str, float | None]]] = []
    for start in range(0, len(missing_points), BATCH_SIZE):
        chunk = missing_points[start : start + BATCH_SIZE]
        latitudes = ",".join(f"{lat:.4f}" for lat, _ in chunk)
        longitudes = ",".join(f"{lon:.4f}" for _, lon in chunk)

        params = {
            "latitude": latitudes,
            "longitude": longitudes,
            "hourly": "wind_speed_10m,rain,snowfall",
            "wind_speed_unit": "mph",
            "precipitation_unit": "inch",
            "timezone": "UTC",
            "forecast_days": forecast_days,
        }

        try:
            response = requests.get(OPEN_METEO_FORECAST_URL, params=params, timeout=timeout)
        except requests.RequestException as exc:
            raise OpenMeteoUpstreamError(f"Failed to contact Open-Meteo API: {exc}") from exc

        if not response.ok:
            raise OpenMeteoUpstreamError(
                f"Open-Meteo API returned HTTP {response.status_code}: {response.text[:300]}"
            )

        payload = response.json()
        if isinstance(payload, list):
            if len(payload) != len(chunk):
                raise OpenMeteoUpstreamError(
                    f"Open-Meteo returned {len(payload)} locations for {len(chunk)} requested points."
                )
            for item in payload:
                fetched.append(_parse_location_forecast(item))
        elif isinstance(payload, dict):
            if len(chunk) != 1:
                raise OpenMeteoUpstreamError(
                    "Open-Meteo returned a single object for a multi-point request."
                )
            fetched.append(_parse_location_forecast(payload))
        else:
            raise OpenMeteoUpstreamError("Unexpected response format from Open-Meteo API.")

    for orig_idx, (lat, lon), forecast_map in zip(missing_indices, missing_points, fetched):
        cache_key = (round(float(lat), 2), round(float(lon), 2), int(forecast_days))
        _FORECAST_CACHE[cache_key] = (now, forecast_map)
        cached_results[orig_idx] = forecast_map

    return [cached_results[i] for i in range(len(points))]
