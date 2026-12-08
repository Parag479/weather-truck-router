# Weather-Aware Truck Routing — Specification

## Goal
Build a React + Django web application that helps a truck driver choose the safest route based on weather, load weight, and travel time.

## User Inputs
- **Origin & Destination**: Address or place search (geocoded via TomTom Search/Geocoding API).
- **Departure Date/Time**: Local or ISO date/time for trip start.
- **Load Weight**: Weight in pounds (`lb`) used for risk/load rules; converted to kilograms (`kg`) for TomTom truck routing (`vehicleWeight`).
- **Checkpoint Sampling Interval**: Selectable `10`, `25`, or `50` miles.

## Functional Requirements
1. **3 Route Options**:
   - Generate up to 3 truck route options between origin and destination using TomTom Routing API (`travelMode=truck`, `maxAlternatives=2`, `vehicleWeight` in kg).
2. **ETA-Based Checkpoints**:
   - Sample points along each route polyline every `10`, `25`, or `50` miles (plus origin/destination or segment coverage as appropriate).
   - Compute each checkpoint's Estimated Arrival Time (ETA) from departure time and cumulative route travel time/distance.
   - Fetch hourly weather forecasts from Open-Meteo (`mph` for wind, `inch` for precipitation) at each checkpoint's coordinates and ETA hour.
3. **Weather & Load Risk Rules**:
   - Classify each checkpoint across **Wind**, **Rain**, and **Snow**:

   | Condition | Low | Moderate | High | Severe | No Travel |
   | --- | --- | --- | --- | --- | --- |
   | **Wind** | `< 25 mph` | `25–34 mph` | `35–44 mph` | `45–54 mph` | `>= 55 mph` |
   | **Rain** | `< 0.10 in/hr` | `0.10–0.25 in/hr` | `0.25–0.50 in/hr` | `0.50–1.00 in/hr` | `> 1.00 in/hr` |
   | **Snow** | `< 0.5 in/hr` | `0.5–1.0 in/hr` | `1.0–2.0 in/hr` | `2.0–3.0 in/hr` | `> 3.0 in/hr` |

   - Apply **Load Rules** (using load weight in `lb`):
     - Wind `>= 55 mph` -> **No Travel** for any load.
     - Wind `45–54 mph` + load `> 30,000 lb` -> **No Travel**.
     - Wind `35–44 mph` + load `> 40,000 lb` -> **Severe**.
   - Overall checkpoint risk is the highest severity across Wind (after load rules), Rain, and Snow.
4. **Route Recommendation**:
   - Rank routes and recommend the best route balancing weather risk and travel time.
   - Compute per-route summaries: total distance (miles), travel time, miles per risk level, average risk score, and unknown-forecast counts.
5. **Interactive Map & Route UI**:
   - Display all 3 routes, sampled checkpoints colored by risk level, checkpoint ETA & weather details, and route summaries on a MapLibre map.
   - Clearly highlight the recommended route and allow selecting/inspecting each route and checkpoint.
6. **0–48 Hour Corridor Weather Heatmap**:
   - Display a weather risk heatmap along the trip corridor.
   - Provide a `0–48` hour forecast slider relative to trip start / forecast window.
   - Moving the slider must update the heatmap smoothly client-side from pre-fetched `0–48h` hourly grid/corridor forecast data with **zero API calls on slider move**.

## Assumptions
1. **Boundary Values**:
   - Exact threshold boundary values go to the **higher** risk level, **except** Rain `1.00 in/hr` and Snow `3.0 in/hr` stay **Severe** (`>` required for No Travel).
   - Explicitly:
     - **Wind (mph)**: `< 25` Low; `25 <= w < 35` Moderate; `35 <= w < 45` High; `45 <= w < 55` Severe; `w >= 55` No Travel.
       - Load rules follow the same wind bands: `35 <= w < 45` with load `> 40,000 lb` -> Severe; `45 <= w < 55` with load `> 30,000 lb` -> No Travel.
     - **Rain (in/hr)**: `< 0.10` Low; `0.10 <= r < 0.25` Moderate; `0.25 <= r < 0.50` High; `0.50 <= r <= 1.00` Severe; `r > 1.00` No Travel.
     - **Snow (in/hr)**: `< 0.5` Low; `0.5 <= s < 1.0` Moderate; `1.0 <= s < 2.0` High; `2.0 <= s <= 3.0` Severe; `s > 3.0` No Travel.
2. **Route Ranking Criteria**:
   - Rank routes in this exact lexicographical priority order (adding **Fewest No Travel miles** before the PDF's four criteria):
     1. Fewest **No Travel** miles
     2. Fewest **Severe** miles
     3. Fewest **High** miles
     4. Lowest **average risk**
     5. Shortest **travel time**
3. **Wind Definition**:
   - Wind means **sustained wind speed** (10-meter sustained wind speed in `mph` from Open-Meteo), not wind gusts.
4. **Missing Forecast Data**:
   - If forecast data for any checkpoint or condition is missing (`null`, out of forecast horizon, or unavailable), that condition/checkpoint risk is classified as `"unknown"` — **never** `Low`.
   - Unknown checkpoints are surfaced explicitly in checkpoint details and route summaries rather than silently treated as safe (`Low`).
5. **No Fake Data & Units**:
   - User enters load weight in `lb`; backend converts `lb` to `kg` (`round(lb * 0.45359237)`) for TomTom truck routing.
   - Weather is requested from Open-Meteo in `mph` and `inch` (converting Open-Meteo snowfall from `cm` to `inch` if the API returns snowfall in `cm` regardless of `precipitation_unit`).

## Deliverables & Priorities
- GitHub repository with clean commit history and tests.
- Deployment configuration for Render (backend) and Vercel (frontend).
- Comprehensive `README.md`.
- Prioritize correctness, testability, clarity, and smooth map/heatmap performance over extra features.
