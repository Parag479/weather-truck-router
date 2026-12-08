"""
TomTom Search (Geocoding) and Truck Routing API client.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from urllib.parse import quote

import requests
from django.conf import settings

METERS_PER_MILE = 1609.344
KG_PER_LB = 0.45359237

TOMTOM_SEARCH_URL = "https://api.tomtom.com/search/2/search/{query}.json"
TOMTOM_ROUTE_URL = "https://api.tomtom.com/routing/1/calculateRoute/{locations}/json"


class TomTomConfigError(Exception):
    """Raised when TOMTOM_API_KEY is missing or invalid."""


class TomTomUpstreamError(Exception):
    """Raised when TomTom API returns an error or unreachable response."""


def lb_to_kg(load_lb: float) -> int:
    """Convert load weight in pounds (lb) to TomTom vehicleWeight in kilograms (kg)."""
    if load_lb < 0:
        raise ValueError("load_lb must be non-negative.")
    return max(1, round(float(load_lb) * KG_PER_LB))


def _get_api_key() -> str:
    key = getattr(settings, "TOMTOM_API_KEY", "") or ""
    key = key.strip()
    if not key:
        raise TomTomConfigError(
            "TOMTOM_API_KEY is not configured in backend/.env. "
            "Add your TomTom API key to backend/.env and restart the server."
        )
    return key


def _format_depart_at(depart_at: datetime | str | None) -> str | None:
    if depart_at is None:
        return None
    if isinstance(depart_at, str):
        parsed = datetime.fromisoformat(depart_at.replace("Z", "+00:00"))
    else:
        parsed = depart_at
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    else:
        parsed = parsed.astimezone(timezone.utc)
    return parsed.strftime("%Y-%m-%dT%H:%M:%SZ")


def geocode_place(query: str, limit: int = 5, timeout: int = 12) -> list[dict[str, Any]]:
    """
    Search places/addresses via TomTom Search API and return normalized candidates.
    """
    cleaned = (query or "").strip()
    if not cleaned:
        raise ValueError("Query string 'q' must not be empty.")

    api_key = _get_api_key()
    url = TOMTOM_SEARCH_URL.format(query=quote(cleaned, safe=""))
    params = {
        "key": api_key,
        "limit": max(1, min(int(limit), 10)),
        "typeahead": "true",
    }

    try:
        response = requests.get(url, params=params, timeout=timeout)
    except requests.RequestException as exc:
        raise TomTomUpstreamError(f"Failed to contact TomTom geocoding API: {exc}") from exc

    if response.status_code in (401, 403):
        raise TomTomConfigError("TomTom API key was rejected (401/403). Check TOMTOM_API_KEY in backend/.env.")
    if not response.ok:
        raise TomTomUpstreamError(
            f"TomTom geocoding API returned HTTP {response.status_code}: {response.text[:300]}"
        )

    payload = response.json()
    results = []
    for item in payload.get("results", []):
        pos = item.get("position") or {}
        lat = pos.get("lat")
        lon = pos.get("lon")
        if lat is None or lon is None:
            continue
        addr = item.get("address") or {}
        poi = item.get("poi") or {}
        freeform = addr.get("freeformAddress") or ""
        label = f"{poi['name']} — {freeform}" if poi.get("name") and freeform else (freeform or poi.get("name") or cleaned)
        results.append(
            {
                "label": label,
                "lat": float(lat),
                "lon": float(lon),
                "municipality": addr.get("municipality", ""),
                "state": addr.get("countrySubdivision", ""),
                "country": addr.get("countryCode", ""),
            }
        )
    return results


def _parse_tomtom_route(raw_route: dict[str, Any], index: int) -> dict[str, Any]:
    summary = raw_route.get("summary") or {}
    length_meters = float(summary.get("lengthInMeters") or 0.0)
    travel_time_seconds = float(summary.get("travelTimeInSeconds") or 0.0)

    coordinates: list[list[float]] = []
    for leg in raw_route.get("legs", []):
        for pt in leg.get("points", []):
            lat = pt.get("latitude")
            lon = pt.get("longitude")
            if lat is not None and lon is not None:
                # GeoJSON order: [lon, lat]
                coordinates.append([float(lon), float(lat)])

    return {
        "id": f"route-{index + 1}",
        "name": f"Route {index + 1}",
        "distance_miles": round(length_meters / METERS_PER_MILE, 2),
        "length_meters": length_meters,
        "travel_time_seconds": travel_time_seconds,
        "coordinates": coordinates,
    }


def _route_signature(route: dict[str, Any]) -> tuple[int, int, int]:
    coords = route["coordinates"]
    mid = coords[len(coords) // 2] if coords else [0.0, 0.0]
    return (
        round(route["length_meters"] / 500),
        round(mid[0] * 100),
        round(mid[1] * 100),
    )


def _request_tomtom_routes(
    api_key: str,
    locations: str,
    vehicle_weight_kg: int,
    depart_at_iso: str | None,
    max_alternatives: int = 2,
    route_type: str = "fastest",
    avoid: str | None = None,
    timeout: int = 20,
) -> list[dict[str, Any]]:
    url = TOMTOM_ROUTE_URL.format(locations=locations)
    params: dict[str, Any] = {
        "key": api_key,
        "travelMode": "truck",
        "vehicleWeight": vehicle_weight_kg,
        "maxAlternatives": max_alternatives,
        "alternativeType": "anyRoute",
        "routeType": route_type,
        "traffic": "true",
    }
    if depart_at_iso:
        params["departAt"] = depart_at_iso
    if avoid:
        params["avoid"] = avoid

    try:
        response = requests.get(url, params=params, timeout=timeout)
    except requests.RequestException as exc:
        raise TomTomUpstreamError(f"Failed to contact TomTom routing API: {exc}") from exc

    if response.status_code in (401, 403):
        raise TomTomConfigError("TomTom API key was rejected (401/403). Check TOMTOM_API_KEY in backend/.env.")
    if not response.ok:
        raise TomTomUpstreamError(
            f"TomTom routing API returned HTTP {response.status_code}: {response.text[:300]}"
        )

    payload = response.json()
    return payload.get("routes", [])


def fetch_truck_routes(
    origin_lat: float,
    origin_lon: float,
    dest_lat: float,
    dest_lon: float,
    load_lb: float,
    depart_at: datetime | str | None = None,
    target_count: int = 3,
    timeout: int = 20,
) -> list[dict[str, Any]]:
    """
    Fetch up to 3 truck route options from TomTom Routing API using vehicleWeight in kg.
    If the primary call returns fewer than 3 distinct routes, issues supplementary
    TomTom requests (shortest / avoid tollRoads) to surface real alternative corridors.
    """
    api_key = _get_api_key()
    vehicle_weight_kg = lb_to_kg(load_lb)
    depart_at_iso = _format_depart_at(depart_at)
    locations = f"{origin_lat},{origin_lon}:{dest_lat},{dest_lon}"

    collected: list[dict[str, Any]] = []
    seen_signatures: set[tuple[int, int, int]] = set()

    def _add_raw_routes(raw_list: list[dict[str, Any]]) -> None:
        for raw in raw_list:
            parsed = _parse_tomtom_route(raw, len(collected))
            if not parsed["coordinates"]:
                continue
            sig = _route_signature(parsed)
            if sig in seen_signatures:
                continue
            seen_signatures.add(sig)
            collected.append(parsed)
            if len(collected) >= target_count:
                break

    primary_raw = _request_tomtom_routes(
        api_key=api_key,
        locations=locations,
        vehicle_weight_kg=vehicle_weight_kg,
        depart_at_iso=depart_at_iso,
        max_alternatives=2,
        route_type="fastest",
        timeout=timeout,
    )
    _add_raw_routes(primary_raw)

    # Fallback queries only if TomTom returned fewer than 3 distinct routes
    fallback_strategies = (
        {"route_type": "shortest", "avoid": None},
        {"route_type": "fastest", "avoid": "tollRoads"},
    )
    for strategy in fallback_strategies:
        if len(collected) >= target_count:
            break
        extra_raw = _request_tomtom_routes(
            api_key=api_key,
            locations=locations,
            vehicle_weight_kg=vehicle_weight_kg,
            depart_at_iso=depart_at_iso,
            max_alternatives=1,
            route_type=strategy["route_type"],
            avoid=strategy["avoid"],
            timeout=timeout,
        )
        _add_raw_routes(extra_raw)

    if not collected:
        raise TomTomUpstreamError("TomTom routing API returned no valid truck routes for these coordinates.")

    # Re-number ids/names cleanly
    for idx, route in enumerate(collected):
        route["id"] = f"route-{idx + 1}"
        route["name"] = f"Route {idx + 1}"

    return collected
