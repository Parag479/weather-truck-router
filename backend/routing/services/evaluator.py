"""
Orchestrates checkpoint sampling, ETA Open-Meteo lookup, risk classification,
route summarization, and route ranking.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Sequence

from routing.risk import classify_checkpoint, rank_routes, summarize_route_risk
from routing.services.checkpoints import sample_route_checkpoints
from routing.services.weather import fetch_hourly_forecasts


def _coord_key(lat: float, lon: float) -> tuple[float, float]:
    return (round(float(lat), 2), round(float(lon), 2))


def evaluate_routes_with_weather(
    raw_routes: Sequence[dict[str, Any]],
    departure_dt: datetime,
    load_weight_lb: float,
    sample_interval_miles: int,
) -> tuple[list[dict[str, Any]], dict[tuple[float, float], dict[str, dict[str, float | None]]]]:
    """
    Sample checkpoints along each route, batch-fetch Open-Meteo hourly forecasts,
    classify ETA weather + load risks, summarize route mileage, and rank routes.
    Returns (ranked_routes, forecast_by_coord) so callers can reuse fetched hourly data.
    """
    sampled_per_route: list[list[dict[str, Any]]] = []
    unique_coords: list[tuple[float, float]] = []
    seen_coords: set[tuple[float, float]] = set()

    for route in raw_routes:
        checkpoints = sample_route_checkpoints(
            coordinates=route["coordinates"],
            total_miles=route["distance_miles"],
            travel_time_seconds=route["travel_time_seconds"],
            departure_dt=departure_dt,
            interval_miles=sample_interval_miles,
        )
        sampled_per_route.append(checkpoints)
        for cp in checkpoints:
            key = _coord_key(cp["lat"], cp["lon"])
            if key not in seen_coords:
                seen_coords.add(key)
                unique_coords.append(key)

    forecast_list = fetch_hourly_forecasts(unique_coords)
    forecast_by_coord: dict[tuple[float, float], dict[str, dict[str, float | None]]] = dict(
        zip(unique_coords, forecast_list)
    )

    evaluated: list[dict[str, Any]] = []
    for route, checkpoints in zip(raw_routes, sampled_per_route):
        enriched_checkpoints: list[dict[str, Any]] = []
        for cp in checkpoints:
            coord = _coord_key(cp["lat"], cp["lon"])
            hour_map = forecast_by_coord.get(coord) or {}
            weather_at_eta = hour_map.get(cp["eta_hour_utc"])

            if weather_at_eta is None:
                wind_mph = None
                rain_in_hr = None
                snow_in_hr = None
            else:
                wind_mph = weather_at_eta.get("wind_mph")
                rain_in_hr = weather_at_eta.get("rain_in_hr")
                snow_in_hr = weather_at_eta.get("snow_in_hr")

            risk_result = classify_checkpoint(
                wind_mph=wind_mph,
                rain_in_hr=rain_in_hr,
                snow_in_hr=snow_in_hr,
                load_lb=load_weight_lb,
            )

            enriched_checkpoints.append(
                {
                    **cp,
                    "weather": {
                        "wind_mph": wind_mph,
                        "rain_in_hr": rain_in_hr,
                        "snow_in_hr": snow_in_hr,
                    },
                    **risk_result,
                }
            )

        summary = summarize_route_risk(
            checkpoints=enriched_checkpoints,
            total_miles=route["distance_miles"],
            travel_time_seconds=route["travel_time_seconds"],
        )

        evaluated.append(
            {
                **route,
                "checkpoints": enriched_checkpoints,
                "summary": summary,
            }
        )

    ranked = rank_routes(evaluated)
    return ranked, forecast_by_coord
