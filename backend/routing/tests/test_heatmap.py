from datetime import datetime, timezone
from unittest.mock import patch

from django.test import SimpleTestCase

from routing.risk import RISK_HIGH, RISK_LOW, RISK_NO_TRAVEL, RISK_UNKNOWN
from routing.services.evaluator import evaluate_routes_with_weather
from routing.services.heatmap import build_corridor_heatmap, deduplicate_corridor_points


class CorridorHeatmapTests(SimpleTestCase):
    def test_deduplicate_corridor_points(self):
        points = [
            (41.88, -87.63),
            (41.89, -87.64),
            (42.50, -88.20),
        ]
        deduped = deduplicate_corridor_points(points, grid_degrees=0.15)
        self.assertEqual(len(deduped), 2)

    def test_build_corridor_heatmap_49_hours_and_unknown_fallback(self):
        depart = datetime(2026, 12, 8, 12, 30, tzinfo=timezone.utc)
        forecast_by_coord = {
            (41.88, -87.63): {
                "2026-12-08T12:00": {"wind_mph": 10.0, "rain_in_hr": 0.0, "snow_in_hr": 0.0},
                "2026-12-08T13:00": {"wind_mph": 38.0, "rain_in_hr": 0.0, "snow_in_hr": 0.0},
                "2026-12-10T12:00": {"wind_mph": 60.0, "rain_in_hr": 0.0, "snow_in_hr": 0.0},
            }
        }
        heatmap = build_corridor_heatmap(
            corridor_points=[(41.88, -87.63)],
            forecast_by_coord=forecast_by_coord,
            coord_key_fn=lambda lat, lon: (round(lat, 2), round(lon, 2)),
            departure_dt=depart,
            load_weight_lb=25000,
            max_hours=48,
        )
        self.assertEqual(heatmap["max_hour"], 48)
        self.assertEqual(len(heatmap["points"]), 1)
        risks = heatmap["points"][0]["risks"]
        self.assertEqual(len(risks), 49)
        self.assertEqual(risks[0], RISK_LOW)
        self.assertEqual(risks[1], RISK_HIGH)
        self.assertEqual(risks[2], RISK_UNKNOWN)
        self.assertEqual(risks[48], RISK_NO_TRAVEL)

    @patch("routing.services.evaluator.fetch_hourly_forecasts")
    def test_evaluator_includes_heatmap_without_extra_fetch(self, mock_fetch):
        depart = datetime(2026, 12, 8, 12, 0, tzinfo=timezone.utc)
        raw_routes = [
            {
                "id": "route-1",
                "name": "Route 1",
                "distance_miles": 50.0,
                "length_meters": 80467.2,
                "travel_time_seconds": 3600.0,
                "coordinates": [[-90.0, 40.0], [-90.0, 40.72]],
            }
        ]
        mock_fetch.side_effect = lambda pts, **kw: [
            {"2026-12-08T12:00": {"wind_mph": 15.0, "rain_in_hr": 0.0, "snow_in_hr": 0.0}}
            for _ in pts
        ]
        _, heatmap = evaluate_routes_with_weather(
            raw_routes=raw_routes,
            departure_dt=depart,
            load_weight_lb=20000,
            sample_interval_miles=50,
        )
        # Only one batch call to Open-Meteo
        self.assertEqual(mock_fetch.call_count, 1)
        # 50-mile interval still yields >= 25-mile corridor coverage (3 points: 0, 25, 50)
        self.assertGreaterEqual(len(heatmap["points"]), 2)
        self.assertEqual(len(heatmap["points"][0]["risks"]), 49)
