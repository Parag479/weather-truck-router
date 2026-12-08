"""
Pure, side-effect-free weather and load risk classification, segment mileage
attribution, and route ranking logic.
"""

from __future__ import annotations

import math
from typing import Any, Sequence

RISK_LOW = "Low"
RISK_MODERATE = "Moderate"
RISK_HIGH = "High"
RISK_SEVERE = "Severe"
RISK_NO_TRAVEL = "No Travel"
RISK_UNKNOWN = "unknown"

RISK_ORDER: dict[str, int] = {
    RISK_LOW: 1,
    RISK_MODERATE: 2,
    RISK_HIGH: 3,
    RISK_SEVERE: 4,
    RISK_NO_TRAVEL: 5,
}

ALL_RISK_LEVELS: tuple[str, ...] = (
    RISK_LOW,
    RISK_MODERATE,
    RISK_HIGH,
    RISK_SEVERE,
    RISK_NO_TRAVEL,
    RISK_UNKNOWN,
)


def _is_missing(value: float | int | None) -> bool:
    if value is None:
        return True
    try:
        numeric = float(value)
    except (TypeError, ValueError):
        return True
    return not math.isfinite(numeric)


def _validate_non_negative(value: float | int, name: str) -> float:
    numeric = float(value)
    if not math.isfinite(numeric) or numeric < 0:
        raise ValueError(f"{name} must be a non-negative finite number.")
    return numeric


def classify_wind(wind_mph: float | None, load_lb: float) -> str:
    """
    Classify sustained wind speed (mph) with truck load weight overrides (lb).
    Boundary values go to the higher risk level.
    """
    load = _validate_non_negative(load_lb, "load_lb")
    if _is_missing(wind_mph):
        return RISK_UNKNOWN

    wind = _validate_non_negative(wind_mph, "wind_mph")

    if wind >= 55.0:
        return RISK_NO_TRAVEL
    if wind >= 45.0:
        return RISK_NO_TRAVEL if load > 30000.0 else RISK_SEVERE
    if wind >= 35.0:
        return RISK_SEVERE if load > 40000.0 else RISK_HIGH
    if wind >= 25.0:
        return RISK_MODERATE
    return RISK_LOW


def classify_rain(rain_in_hr: float | None) -> str:
    """
    Classify rain rate (in/hr).
    Boundary values go to the higher risk level, except 1.00 in/hr stays Severe.
    """
    if _is_missing(rain_in_hr):
        return RISK_UNKNOWN

    rain = _validate_non_negative(rain_in_hr, "rain_in_hr")

    if rain > 1.00:
        return RISK_NO_TRAVEL
    if rain >= 0.50:
        return RISK_SEVERE
    if rain >= 0.25:
        return RISK_HIGH
    if rain >= 0.10:
        return RISK_MODERATE
    return RISK_LOW


def classify_snow(snow_in_hr: float | None) -> str:
    """
    Classify snow rate (in/hr).
    Boundary values go to the higher risk level, except 3.0 in/hr stays Severe.
    """
    if _is_missing(snow_in_hr):
        return RISK_UNKNOWN

    snow = _validate_non_negative(snow_in_hr, "snow_in_hr")

    if snow > 3.0:
        return RISK_NO_TRAVEL
    if snow >= 2.0:
        return RISK_SEVERE
    if snow >= 1.0:
        return RISK_HIGH
    if snow >= 0.5:
        return RISK_MODERATE
    return RISK_LOW


def classify_checkpoint(
    wind_mph: float | None,
    rain_in_hr: float | None,
    snow_in_hr: float | None,
    load_lb: float,
) -> dict[str, str]:
    """
    Classify all weather hazards at a checkpoint and combine into overall risk.
    Any missing forecast condition yields 'unknown' unless another known condition
    already triggers 'No Travel'. Missing forecasts are never classified as Low.
    """
    wind_risk = classify_wind(wind_mph, load_lb)
    rain_risk = classify_rain(rain_in_hr)
    snow_risk = classify_snow(snow_in_hr)

    risks = (wind_risk, rain_risk, snow_risk)
    if RISK_NO_TRAVEL in risks:
        overall_risk = RISK_NO_TRAVEL
    elif RISK_UNKNOWN in risks:
        overall_risk = RISK_UNKNOWN
    else:
        overall_risk = max(risks, key=lambda r: RISK_ORDER[r])

    return {
        "overall_risk": overall_risk,
        "wind_risk": wind_risk,
        "rain_risk": rain_risk,
        "snow_risk": snow_risk,
    }


def attribute_checkpoint_miles(
    checkpoints: Sequence[dict[str, Any]],
    total_miles: float,
) -> list[float]:
    """
    Attribute route mileage to each checkpoint using midpoint boundaries along the route
    so that segment miles sum to total_miles.
    """
    total = _validate_non_negative(total_miles, "total_miles")
    count = len(checkpoints)
    if count == 0:
        return []
    if count == 1:
        return [total]

    distances = [float(cp["distance_miles"]) for cp in checkpoints]
    segments: list[float] = []
    for idx, dist in enumerate(distances):
        start = 0.0 if idx == 0 else (distances[idx - 1] + dist) / 2.0
        end = total if idx == count - 1 else (dist + distances[idx + 1]) / 2.0
        segments.append(max(0.0, end - start))
    return segments


def summarize_route_risk(
    checkpoints: Sequence[dict[str, Any]],
    total_miles: float,
    travel_time_seconds: float,
) -> dict[str, Any]:
    """
    Compute mileage per risk level, distance-weighted average risk score across known
    checkpoints, and unknown checkpoint counts for a route.
    """
    total = _validate_non_negative(total_miles, "total_miles")
    duration = _validate_non_negative(travel_time_seconds, "travel_time_seconds")

    explicit_segments = all("segment_miles" in cp for cp in checkpoints)
    if explicit_segments and checkpoints:
        segment_miles_list = [
            _validate_non_negative(cp["segment_miles"], "segment_miles")
            for cp in checkpoints
        ]
    else:
        segment_miles_list = attribute_checkpoint_miles(checkpoints, total)

    miles_by_risk: dict[str, float] = {level: 0.0 for level in ALL_RISK_LEVELS}
    weighted_risk_sum = 0.0
    known_miles = 0.0
    unknown_checkpoints = 0

    for cp, seg_miles in zip(checkpoints, segment_miles_list):
        risk = cp.get("overall_risk")
        if risk not in miles_by_risk:
            risk = RISK_UNKNOWN
        miles_by_risk[risk] += seg_miles
        if risk == RISK_UNKNOWN:
            unknown_checkpoints += 1
        else:
            weighted_risk_sum += RISK_ORDER[risk] * seg_miles
            known_miles += seg_miles

    average_risk: float | None = (
        round(weighted_risk_sum / known_miles, 4) if known_miles > 0 else None
    )

    return {
        "total_miles": round(total, 2),
        "travel_time_seconds": round(duration, 2),
        "low_miles": round(miles_by_risk[RISK_LOW], 2),
        "moderate_miles": round(miles_by_risk[RISK_MODERATE], 2),
        "high_miles": round(miles_by_risk[RISK_HIGH], 2),
        "severe_miles": round(miles_by_risk[RISK_SEVERE], 2),
        "no_travel_miles": round(miles_by_risk[RISK_NO_TRAVEL], 2),
        "unknown_miles": round(miles_by_risk[RISK_UNKNOWN], 2),
        "unknown_checkpoints": unknown_checkpoints,
        "average_risk": average_risk,
    }


def route_sort_key(route: dict[str, Any]) -> tuple[float, float, float, float, float]:
    """
    Lexicographical sort key matching SPEC.md:
    1. Fewest No Travel miles
    2. Fewest Severe miles
    3. Fewest High miles
    4. Lowest average risk (unknown-only routes sort after known routes)
    5. Shortest travel time
    """
    summary = route["summary"]
    avg_risk = summary["average_risk"]
    avg_risk_key = float(avg_risk) if avg_risk is not None else float("inf")
    return (
        float(summary["no_travel_miles"]),
        float(summary["severe_miles"]),
        float(summary["high_miles"]),
        avg_risk_key,
        float(summary["travel_time_seconds"]),
    )


def rank_routes(routes: Sequence[dict[str, Any]]) -> list[dict[str, Any]]:
    """
    Return a new list of route dicts sorted from best (rank 1, is_recommended=True)
    to worst according to route_sort_key.
    """
    sorted_routes = sorted(routes, key=route_sort_key)
    ranked: list[dict[str, Any]] = []
    for idx, route in enumerate(sorted_routes, start=1):
        ranked.append(
            {
                **route,
                "rank": idx,
                "is_recommended": idx == 1,
            }
        )
    return ranked
