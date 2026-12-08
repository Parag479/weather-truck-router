from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from rest_framework import status
from rest_framework.decorators import api_view
from rest_framework.response import Response

from routing.services.evaluator import evaluate_routes_with_weather
from routing.services.tomtom import (
    TomTomConfigError,
    TomTomUpstreamError,
    fetch_truck_routes,
    geocode_place,
)
from routing.services.weather import OpenMeteoUpstreamError

ALLOWED_INTERVALS = {10, 25, 50}


def _resolve_point(value: Any, field_name: str) -> dict[str, Any]:
    if isinstance(value, dict):
        lat = value.get("lat")
        lon = value.get("lon")
        if lat is None or lon is None:
            raise ValueError(f"{field_name} must include 'lat' and 'lon'.")
        return {
            "lat": float(lat),
            "lon": float(lon),
            "label": str(value.get("label") or f"{lat}, {lon}"),
        }
    if isinstance(value, str) and value.strip():
        candidates = geocode_place(value.strip(), limit=1)
        if not candidates:
            raise ValueError(f"Could not geocode {field_name}: '{value}'.")
        return candidates[0]
    raise ValueError(f"{field_name} must be a coordinate object or non-empty place string.")


def _parse_departure_time(raw_value: Any) -> datetime:
    if not raw_value or not isinstance(raw_value, str):
        raise ValueError("departure_time must be an ISO-8601 datetime string.")
    parsed = datetime.fromisoformat(raw_value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


@api_view(["GET"])
def health_check(request):
    return Response({"status": "ok"})


@api_view(["GET"])
def geocode_view(request):
    query = (request.query_params.get("q") or "").strip()
    if not query:
        return Response(
            {"error": "Query parameter 'q' is required."},
            status=status.HTTP_400_BAD_REQUEST,
        )
    try:
        results = geocode_place(query, limit=5)
    except TomTomConfigError as exc:
        return Response({"error": str(exc)}, status=status.HTTP_503_SERVICE_UNAVAILABLE)
    except TomTomUpstreamError as exc:
        return Response({"error": str(exc)}, status=status.HTTP_502_BAD_GATEWAY)
    except ValueError as exc:
        return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)

    return Response({"results": results})


@api_view(["POST"])
def routes_view(request):
    data = request.data or {}
    try:
        load_raw = data.get("load_weight_lb")
        if load_raw is None:
            raise ValueError("load_weight_lb is required.")
        load_weight_lb = float(load_raw)
        if load_weight_lb < 0:
            raise ValueError("load_weight_lb must be non-negative.")

        interval_raw = data.get("sample_interval_miles", 25)
        sample_interval_miles = int(interval_raw)
        if sample_interval_miles not in ALLOWED_INTERVALS:
            raise ValueError("sample_interval_miles must be 10, 25, or 50.")

        departure_dt = _parse_departure_time(data.get("departure_time"))
        origin = _resolve_point(data.get("origin"), "origin")
        destination = _resolve_point(data.get("destination"), "destination")
    except TomTomConfigError as exc:
        return Response({"error": str(exc)}, status=status.HTTP_503_SERVICE_UNAVAILABLE)
    except TomTomUpstreamError as exc:
        return Response({"error": str(exc)}, status=status.HTTP_502_BAD_GATEWAY)
    except (ValueError, TypeError) as exc:
        return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)

    try:
        raw_routes = fetch_truck_routes(
            origin_lat=origin["lat"],
            origin_lon=origin["lon"],
            dest_lat=destination["lat"],
            dest_lon=destination["lon"],
            load_lb=load_weight_lb,
            depart_at=departure_dt,
        )
        ranked_routes, corridor_heatmap = evaluate_routes_with_weather(
            raw_routes=raw_routes,
            departure_dt=departure_dt,
            load_weight_lb=load_weight_lb,
            sample_interval_miles=sample_interval_miles,
        )
    except TomTomConfigError as exc:
        return Response({"error": str(exc)}, status=status.HTTP_503_SERVICE_UNAVAILABLE)
    except (TomTomUpstreamError, OpenMeteoUpstreamError) as exc:
        return Response({"error": str(exc)}, status=status.HTTP_502_BAD_GATEWAY)

    recommended_id = ranked_routes[0]["id"] if ranked_routes else None

    return Response(
        {
            "origin": origin,
            "destination": destination,
            "departure_time": departure_dt.isoformat(),
            "load_weight_lb": load_weight_lb,
            "sample_interval_miles": sample_interval_miles,
            "recommended_route_id": recommended_id,
            "routes": ranked_routes,
            "corridor_heatmap": corridor_heatmap,
        }
    )
