from datetime import datetime, timezone
from unittest.mock import MagicMock, patch

from django.test import SimpleTestCase, override_settings
from rest_framework.test import APIClient

from routing.risk import RISK_NO_TRAVEL, RISK_SEVERE, RISK_UNKNOWN
from routing.services.checkpoints import haversine_miles, round_to_nearest_utc_hour, sample_route_checkpoints
from routing.services.evaluator import evaluate_routes_with_weather
from routing.services.weather import OpenMeteoUpstreamError, _FORECAST_CACHE, fetch_hourly_forecasts


class CheckpointSamplingTests(SimpleTestCase):
    def test_haversine_sanity(self):
        # Approx 1 degree latitude ~ 69 miles
        dist = haversine_miles(40.0, -90.0, 41.0, -90.0)
        self.assertAlmostEqual(dist, 69.09, delta=0.5)

    def test_round_to_nearest_utc_hour(self):
        dt_floor = datetime(2026, 12, 8, 15, 14, tzinfo=timezone.utc)
        dt_ceil = datetime(2026, 12, 8, 15, 45, tzinfo=timezone.utc)
        self.assertEqual(round_to_nearest_utc_hour(dt_floor), "2026-12-08T15:00")
        self.assertEqual(round_to_nearest_utc_hour(dt_ceil), "2026-12-08T16:00")

    def test_sample_route_checkpoints_spacing_and_eta(self):
        # 100-mile straight route over 2 hours (7200s)
        coords = [[-90.0, 40.0], [-90.0, 41.448]]
        depart = datetime(2026, 12, 8, 12, 0, tzinfo=timezone.utc)
        cps = sample_route_checkpoints(
            coordinates=coords,
            total_miles=100.0,
            travel_time_seconds=7200.0,
            departure_dt=depart,
            interval_miles=25,
        )
        self.assertEqual([cp["distance_miles"] for cp in cps], [0.0, 25.0, 50.0, 75.0, 100.0])
        self.assertEqual(cps[0]["eta_hour_utc"], "2026-12-08T12:00")
        self.assertEqual(cps[2]["eta_seconds"], 3600.0)
        self.assertEqual(cps[2]["eta_hour_utc"], "2026-12-08T13:00")
        self.assertEqual(cps[-1]["eta_hour_utc"], "2026-12-08T14:00")


class WeatherAndEvaluationTests(SimpleTestCase):
    def setUp(self):
        _FORECAST_CACHE.clear()

    @patch("routing.services.weather.requests.get")
    def test_open_meteo_converts_snow_cm_to_inch(self, mock_get):
        resp = MagicMock()
        resp.status_code = 200
        resp.ok = True
        resp.json.return_value = {
            "hourly_units": {"wind_speed_10m": "mp/h", "rain": "inch", "snowfall": "cm"},
            "hourly": {
                "time": ["2026-12-08T12:00", "2026-12-08T13:00"],
                "wind_speed_10m": [20.0, 46.0],
                "rain": [0.05, None],
                "snowfall": [2.54, 0.0],
            },
        }
        mock_get.return_value = resp

        forecasts = fetch_hourly_forecasts([(40.0, -90.0)])
        self.assertEqual(len(forecasts), 1)
        hour12 = forecasts[0]["2026-12-08T12:00"]
        self.assertEqual(hour12["wind_mph"], 20.0)
        self.assertEqual(hour12["rain_in_hr"], 0.05)
        self.assertEqual(hour12["snow_in_hr"], 1.0)
        self.assertIsNone(forecasts[0]["2026-12-08T13:00"]["rain_in_hr"])

    @patch("routing.services.weather.requests.get")
    def test_open_meteo_upstream_error(self, mock_get):
        resp = MagicMock()
        resp.status_code = 502
        resp.ok = False
        resp.text = "Bad Gateway"
        mock_get.return_value = resp
        with self.assertRaises(OpenMeteoUpstreamError):
            fetch_hourly_forecasts([(40.0, -90.0)])

    @patch("routing.services.weather.requests.get")
    def test_open_meteo_cache_avoids_duplicate_requests(self, mock_get):
        resp = MagicMock()
        resp.status_code = 200
        resp.ok = True
        resp.json.return_value = {
            "hourly_units": {"wind_speed_10m": "mp/h", "rain": "inch", "snowfall": "inch"},
            "hourly": {
                "time": ["2026-12-08T12:00"],
                "wind_speed_10m": [15.0],
                "rain": [0.0],
                "snowfall": [0.0],
            },
        }
        mock_get.return_value = resp
        fetch_hourly_forecasts([(40.0, -90.0)])
        fetch_hourly_forecasts([(40.0, -90.0)])
        self.assertEqual(mock_get.call_count, 1)

    @patch("routing.services.evaluator.fetch_hourly_forecasts")
    def test_evaluate_routes_ranks_and_handles_missing_hours(self, mock_fetch):
        depart = datetime(2026, 12, 8, 12, 0, tzinfo=timezone.utc)
        raw_routes = [
            {
                "id": "route-1",
                "name": "Route 1",
                "distance_miles": 50.0,
                "length_meters": 80467.2,
                "travel_time_seconds": 3600.0,
                "coordinates": [[-90.0, 40.0], [-90.0, 40.72]],
            },
            {
                "id": "route-2",
                "name": "Route 2",
                "distance_miles": 50.0,
                "length_meters": 80467.2,
                "travel_time_seconds": 3600.0,
                "coordinates": [[-91.0, 40.0], [-91.0, 40.72]],
            },
        ]

        # route-1 points have 48 mph wind (with 35000 lb -> No Travel!)
        # route-2 points have 36 mph wind (with 35000 lb -> High, wait: >40k would be Severe; and one missing hour -> unknown)
        def fake_fetch(points, **kwargs):
            out = []
            for lat, lon in points:
                if lon == -90.0:
                    out.append(
                        {
                            "2026-12-08T12:00": {"wind_mph": 48.0, "rain_in_hr": 0.0, "snow_in_hr": 0.0},
                            "2026-12-08T13:00": {"wind_mph": 48.0, "rain_in_hr": 0.0, "snow_in_hr": 0.0},
                        }
                    )
                else:
                    out.append(
                        {
                            "2026-12-08T12:00": {"wind_mph": 40.0, "rain_in_hr": 0.0, "snow_in_hr": 0.0},
                            # 13:00 missing -> unknown
                        }
                    )
            return out

        mock_fetch.side_effect = fake_fetch
        ranked, _ = evaluate_routes_with_weather(
            raw_routes=raw_routes,
            departure_dt=depart,
            load_weight_lb=35000,
            sample_interval_miles=50,
        )
        # route-2 has 0 No Travel miles vs route-1 having 50 No Travel miles -> route-2 wins!
        self.assertEqual(ranked[0]["id"], "route-2")
        self.assertTrue(ranked[0]["is_recommended"])
        self.assertEqual(ranked[1]["checkpoints"][0]["overall_risk"], RISK_NO_TRAVEL)
        self.assertEqual(ranked[0]["checkpoints"][1]["overall_risk"], RISK_UNKNOWN)

    @override_settings(TOMTOM_API_KEY="test-key")
    @patch("routing.views.fetch_truck_routes")
    @patch("routing.services.evaluator.fetch_hourly_forecasts")
    def test_routes_endpoint_end_to_end(self, mock_weather, mock_tomtom):
        mock_tomtom.return_value = [
            {
                "id": "route-1",
                "name": "Route 1",
                "distance_miles": 25.0,
                "length_meters": 40233.6,
                "travel_time_seconds": 1800.0,
                "coordinates": [[-87.63, 41.88], [-87.90, 42.10]],
            }
        ]
        mock_weather.return_value = [
            {"2026-12-08T12:00": {"wind_mph": 36.0, "rain_in_hr": 0.0, "snow_in_hr": 0.0}},
            {"2026-12-08T12:00": {"wind_mph": 36.0, "rain_in_hr": 0.0, "snow_in_hr": 0.0}},
        ]
        client = APIClient()
        resp = client.post(
            "/api/routes/",
            {
                "origin": {"lat": 41.88, "lon": -87.63, "label": "Chicago"},
                "destination": {"lat": 42.10, "lon": -87.90, "label": "North"},
                "departure_time": "2026-12-08T12:00:00Z",
                "load_weight_lb": 45000,
                "sample_interval_miles": 25,
            },
            format="json",
        )
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertEqual(body["recommended_route_id"], "route-1")
        # 36 mph + 45000 lb -> Severe!
        self.assertEqual(body["routes"][0]["checkpoints"][0]["overall_risk"], RISK_SEVERE)
