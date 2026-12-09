"""
Orchestrates checkpoint sampling, ETA Open-Meteo lookup, risk classification,
route summarization, route ranking, and 0-48h corridor heatmap generation.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Sequence

from routing.risk import classify_checkpoint, rank_routes, summarize_route_risk
from routing.services.checkpoints import sample_route_checkpoints
from routing.services.heatmap import build_corridor_heatmap
from routing.services.weather import fetch_hourly_forecasts


def _coord_key(lat: float, lon: float) -> tuple[float, float]:
    # 0.1 degree (~7 mi) matches Open-Meteo's ~9-11km grid and cuts quota usage ~80%
    return (round(float(lat), 1), round(float(lon), 1))


def evaluate_routes_with_weather(
    raw_routes: Sequence[dict[str, Any]],
    departure_dt: datetime,
    load_weight_lb: float,
    sample_interval_miles: int,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """
    Sample checkpoints along each route, batch-fetch Open-Meteo hourly forecasts,
    classify ETA weather + load risks, summarize route mileage, rank routes,
    and build the 0-48h corridor heatmap payload from the same forecast batch.
    """
    sampled_per_route: list[list[dict[str, Any]]] = []
    corridor_raw_points: list[tuple[float, float]] = []
    unique_coords: list[tuple[float, float]] = []
    seen_coords: set[tuple[float, float]] = set()

    def _register_coord(lat: float, lon: float) -> None:
        key = _coord_key(lat, lon)
        if key not in seen_coords:
            seen_coords.add(key)
            unique_coords.append(key)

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
            _register_coord(cp["lat"], cp["lon"])
            corridor_raw_points.append((cp["lat"], cp["lon"]))

        # Ensure smooth <=25mi corridor coverage for the heatmap even when user chooses 50mi checkpoints
        if sample_interval_miles > 25:
            dense_cps = sample_route_checkpoints(
                coordinates=route["coordinates"],
                total_miles=route["distance_miles"],
                travel_time_seconds=route["travel_time_seconds"],
                departure_dt=departure_dt,
                interval_miles=25,
            )
            for cp in dense_cps:
                _register_coord(cp["lat"], cp["lon"])
                corridor_raw_points.append((cp["lat"], cp["lon"]))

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
    corridor_heatmap = build_corridor_heatmap(
        corridor_points=corridor_raw_points,
        forecast_by_coord=forecast_by_coord,
        coord_key_fn=_coord_key,
        departure_dt=departure_dt,
        load_weight_lb=load_weight_lb,
        max_hours=48,
    )
    return ranked, corridor_heatmap
