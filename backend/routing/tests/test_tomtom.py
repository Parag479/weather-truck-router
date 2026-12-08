from unittest.mock import MagicMock, patch
from django.test import SimpleTestCase, override_settings
from rest_framework.test import APIClient

from routing.services.tomtom import (
    TomTomConfigError,
    TomTomUpstreamError,
    fetch_truck_routes,
    geocode_place,
    lb_to_kg,
)


def _mock_response(status_code=200, json_data=None, text=""):
    resp = MagicMock()
    resp.status_code = status_code
    resp.ok = 200 <= status_code < 300
    resp.json.return_value = json_data or {}
    resp.text = text
    return resp


class TomTomServiceTests(SimpleTestCase):
    def test_lb_to_kg_conversion(self):
        self.assertEqual(lb_to_kg(40000), 18144)
        self.assertEqual(lb_to_kg(30000), 13608)
        self.assertEqual(lb_to_kg(0), 1)
        with self.assertRaises(ValueError):
            lb_to_kg(-10)

    @override_settings(TOMTOM_API_KEY="")
    def test_missing_api_key_raises_config_error(self):
        with self.assertRaises(TomTomConfigError):
            geocode_place("Chicago, IL")
        with self.assertRaises(TomTomConfigError):
            fetch_truck_routes(41.88, -87.63, 44.98, -93.26, load_lb=35000)

    @override_settings(TOMTOM_API_KEY="test-key")
    @patch("routing.services.tomtom.requests.get")
    def test_geocode_place_parses_results(self, mock_get):
        mock_get.return_value = _mock_response(
            200,
            {
                "results": [
                    {
                        "position": {"lat": 41.8781, "lon": -87.6298},
                        "address": {
                            "freeformAddress": "Chicago, IL",
                            "municipality": "Chicago",
                            "countrySubdivision": "IL",
                            "countryCode": "US",
                        },
                    }
                ]
            },
        )
        results = geocode_place("Chicago")
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]["label"], "Chicago, IL")
        self.assertEqual(results[0]["lat"], 41.8781)
        self.assertEqual(results[0]["lon"], -87.6298)
        called_params = mock_get.call_args.kwargs["params"]
        self.assertEqual(called_params["key"], "test-key")

    @override_settings(TOMTOM_API_KEY="test-key")
    @patch("routing.services.tomtom.requests.get")
    def test_fetch_truck_routes_sends_kg_and_returns_3_routes(self, mock_get):
        mock_get.return_value = _mock_response(
            200,
            {
                "routes": [
                    {
                        "summary": {"lengthInMeters": 160934, "travelTimeInSeconds": 7200},
                        "legs": [
                            {
                                "points": [
                                    {"latitude": 41.88, "longitude": -87.63},
                                    {"latitude": 43.0, "longitude": -89.4},
                                ]
                            }
                        ],
                    },
                    {
                        "summary": {"lengthInMeters": 175000, "travelTimeInSeconds": 7800},
                        "legs": [
                            {
                                "points": [
                                    {"latitude": 41.88, "longitude": -87.63},
                                    {"latitude": 42.5, "longitude": -88.9},
                                ]
                            }
                        ],
                    },
                    {
                        "summary": {"lengthInMeters": 190000, "travelTimeInSeconds": 8400},
                        "legs": [
                            {
                                "points": [
                                    {"latitude": 41.88, "longitude": -87.63},
                                    {"latitude": 42.1, "longitude": -90.1},
                                ]
                            }
                        ],
                    },
                ]
            },
        )

        routes = fetch_truck_routes(
            41.88,
            -87.63,
            44.98,
            -93.26,
            load_lb=40000,
            depart_at="2026-12-08T15:00:00Z",
        )
        self.assertEqual(len(routes), 3)
        self.assertEqual(routes[0]["id"], "route-1")
        self.assertAlmostEqual(routes[0]["distance_miles"], 100.0, places=1)
        self.assertEqual(routes[0]["coordinates"][0], [-87.63, 41.88])

        called_params = mock_get.call_args.kwargs["params"]
        self.assertEqual(called_params["travelMode"], "truck")
        self.assertEqual(called_params["vehicleWeight"], 18144)
        self.assertEqual(called_params["maxAlternatives"], 2)
        self.assertEqual(called_params["departAt"], "2026-12-08T15:00:00Z")

    @override_settings(TOMTOM_API_KEY="test-key")
    @patch("routing.services.tomtom.requests.get")
    def test_upstream_failure_raises_error(self, mock_get):
        mock_get.return_value = _mock_response(500, text="upstream error")
        with self.assertRaises(TomTomUpstreamError):
            fetch_truck_routes(41.88, -87.63, 44.98, -93.26, load_lb=20000)


class RoutesAndGeocodeViewTests(SimpleTestCase):
    def setUp(self):
        self.client = APIClient()

    @override_settings(TOMTOM_API_KEY="")
    def test_geocode_without_key_returns_503(self):
        resp = self.client.get("/api/geocode/?q=Chicago")
        self.assertEqual(resp.status_code, 503)
        self.assertIn("TOMTOM_API_KEY", resp.json()["error"])

    def test_geocode_missing_query_returns_400(self):
        resp = self.client.get("/api/geocode/")
        self.assertEqual(resp.status_code, 400)

    def test_routes_validation_errors(self):
        resp = self.client.post(
            "/api/routes/",
            {
                "origin": {"lat": 41.88, "lon": -87.63},
                "destination": {"lat": 44.98, "lon": -93.26},
                "departure_time": "2026-12-08T15:00:00Z",
                "load_weight_lb": 40000,
                "sample_interval_miles": 15,
            },
            format="json",
        )
        self.assertEqual(resp.status_code, 400)
        self.assertIn("sample_interval_miles", resp.json()["error"])
