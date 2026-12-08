import math
from django.test import SimpleTestCase

from routing.risk import (
    RISK_HIGH,
    RISK_LOW,
    RISK_MODERATE,
    RISK_NO_TRAVEL,
    RISK_SEVERE,
    RISK_UNKNOWN,
    attribute_checkpoint_miles,
    classify_checkpoint,
    classify_rain,
    classify_snow,
    classify_wind,
    rank_routes,
    summarize_route_risk,
)


class WindClassificationTests(SimpleTestCase):
    def test_wind_thresholds_light_load(self):
        self.assertEqual(classify_wind(0.0, 20000), RISK_LOW)
        self.assertEqual(classify_wind(24.99, 20000), RISK_LOW)
        self.assertEqual(classify_wind(25.0, 20000), RISK_MODERATE)
        self.assertEqual(classify_wind(34.99, 20000), RISK_MODERATE)
        self.assertEqual(classify_wind(35.0, 20000), RISK_HIGH)
        self.assertEqual(classify_wind(44.99, 20000), RISK_HIGH)
        self.assertEqual(classify_wind(45.0, 20000), RISK_SEVERE)
        self.assertEqual(classify_wind(54.99, 20000), RISK_SEVERE)
        self.assertEqual(classify_wind(55.0, 0), RISK_NO_TRAVEL)
        self.assertEqual(classify_wind(70.0, 10000), RISK_NO_TRAVEL)

    def test_wind_load_overrides(self):
        # 35-44 mph + >40,000 lb -> Severe (strict > 40,000)
        self.assertEqual(classify_wind(35.0, 40000), RISK_HIGH)
        self.assertEqual(classify_wind(35.0, 40001), RISK_SEVERE)
        self.assertEqual(classify_wind(44.99, 45000), RISK_SEVERE)

        # 45-54 mph + >30,000 lb -> No Travel (strict > 30,000)
        self.assertEqual(classify_wind(45.0, 30000), RISK_SEVERE)
        self.assertEqual(classify_wind(45.0, 30001), RISK_NO_TRAVEL)
        self.assertEqual(classify_wind(54.99, 30001), RISK_NO_TRAVEL)

        # >=55 mph -> No Travel for any load
        self.assertEqual(classify_wind(55.0, 0), RISK_NO_TRAVEL)

    def test_wind_missing_and_invalid(self):
        self.assertEqual(classify_wind(None, 25000), RISK_UNKNOWN)
        self.assertEqual(classify_wind(math.nan, 25000), RISK_UNKNOWN)
        with self.assertRaises(ValueError):
            classify_wind(-1.0, 25000)
        with self.assertRaises(ValueError):
            classify_wind(10.0, -500)


class RainClassificationTests(SimpleTestCase):
    def test_rain_boundaries_with_1_00_exception(self):
        self.assertEqual(classify_rain(0.0), RISK_LOW)
        self.assertEqual(classify_rain(0.099), RISK_LOW)
        self.assertEqual(classify_rain(0.10), RISK_MODERATE)
        self.assertEqual(classify_rain(0.249), RISK_MODERATE)
        self.assertEqual(classify_rain(0.25), RISK_HIGH)
        self.assertEqual(classify_rain(0.499), RISK_HIGH)
        self.assertEqual(classify_rain(0.50), RISK_SEVERE)
        self.assertEqual(classify_rain(1.00), RISK_SEVERE)
        self.assertEqual(classify_rain(1.001), RISK_NO_TRAVEL)

    def test_rain_missing_and_invalid(self):
        self.assertEqual(classify_rain(None), RISK_UNKNOWN)
        self.assertEqual(classify_rain(math.inf), RISK_UNKNOWN)
        with self.assertRaises(ValueError):
            classify_rain(-0.1)


class SnowClassificationTests(SimpleTestCase):
    def test_snow_boundaries_with_3_0_exception(self):
        self.assertEqual(classify_snow(0.0), RISK_LOW)
        self.assertEqual(classify_snow(0.49), RISK_LOW)
        self.assertEqual(classify_snow(0.5), RISK_MODERATE)
        self.assertEqual(classify_snow(0.99), RISK_MODERATE)
        self.assertEqual(classify_snow(1.0), RISK_HIGH)
        self.assertEqual(classify_snow(1.99), RISK_HIGH)
        self.assertEqual(classify_snow(2.0), RISK_SEVERE)
        self.assertEqual(classify_snow(3.0), RISK_SEVERE)
        self.assertEqual(classify_snow(3.01), RISK_NO_TRAVEL)

    def test_snow_missing_and_invalid(self):
        self.assertEqual(classify_snow(None), RISK_UNKNOWN)
        with self.assertRaises(ValueError):
            classify_snow(-0.5)


class CheckpointAndRankingTests(SimpleTestCase):
    def test_checkpoint_max_risk(self):
        result = classify_checkpoint(wind_mph=20.0, rain_in_hr=0.30, snow_in_hr=0.0, load_lb=20000)
        self.assertEqual(result["wind_risk"], RISK_LOW)
        self.assertEqual(result["rain_risk"], RISK_HIGH)
        self.assertEqual(result["snow_risk"], RISK_LOW)
        self.assertEqual(result["overall_risk"], RISK_HIGH)

    def test_checkpoint_unknown_never_low(self):
        result = classify_checkpoint(wind_mph=10.0, rain_in_hr=None, snow_in_hr=0.0, load_lb=20000)
        self.assertEqual(result["overall_risk"], RISK_UNKNOWN)

        all_missing = classify_checkpoint(wind_mph=None, rain_in_hr=None, snow_in_hr=None, load_lb=20000)
        self.assertEqual(all_missing["overall_risk"], RISK_UNKNOWN)

        # Known No Travel still triggers No Travel even if another field is missing
        no_travel_override = classify_checkpoint(wind_mph=60.0, rain_in_hr=None, snow_in_hr=0.0, load_lb=20000)
        self.assertEqual(no_travel_override["overall_risk"], RISK_NO_TRAVEL)

    def test_midpoint_mileage_attribution(self):
        cps = [
            {"distance_miles": 0},
            {"distance_miles": 25},
            {"distance_miles": 50},
            {"distance_miles": 75},
            {"distance_miles": 100},
        ]
        miles = attribute_checkpoint_miles(cps, 100.0)
        self.assertEqual(miles, [12.5, 25.0, 25.0, 25.0, 12.5])
        self.assertAlmostEqual(sum(miles), 100.0)

    def test_summarize_route_risk(self):
        cps = [
            {"distance_miles": 0, "overall_risk": RISK_LOW},
            {"distance_miles": 50, "overall_risk": RISK_SEVERE},
            {"distance_miles": 100, "overall_risk": RISK_UNKNOWN},
        ]
        # Midpoints: [0..25]=25 Low, [25..75]=50 Severe, [75..100]=25 unknown
        summary = summarize_route_risk(cps, total_miles=100.0, travel_time_seconds=7200)
        self.assertEqual(summary["low_miles"], 25.0)
        self.assertEqual(summary["severe_miles"], 50.0)
        self.assertEqual(summary["unknown_miles"], 25.0)
        self.assertEqual(summary["unknown_checkpoints"], 1)
        # Weighted avg over known 75 miles: (1*25 + 4*50) / 75 = 225 / 75 = 3.0
        self.assertEqual(summary["average_risk"], 3.0)

    def test_rank_routes_priority_and_tie_breakers(self):
        def make_route(name, no_travel, severe, high, avg, duration):
            return {
                "id": name,
                "summary": {
                    "no_travel_miles": no_travel,
                    "severe_miles": severe,
                    "high_miles": high,
                    "average_risk": avg,
                    "travel_time_seconds": duration,
                },
            }

        # No Travel beats lower severe/high/time
        r_no_travel = make_route("no_travel", 5, 0, 0, 1.5, 3600)
        r_severe = make_route("severe", 0, 10, 0, 1.8, 3600)
        r_high = make_route("high", 0, 0, 15, 2.0, 3600)
        r_avg_higher = make_route("avg_higher", 0, 0, 0, 1.8, 3000)
        r_slower = make_route("slower", 0, 0, 0, 1.2, 5000)
        r_best = make_route("best", 0, 0, 0, 1.2, 4000)
        r_unknown = make_route("unknown", 0, 0, 0, None, 1000)

        ranked = rank_routes([r_no_travel, r_severe, r_high, r_avg_higher, r_slower, r_best, r_unknown])
        self.assertEqual(
            [r["id"] for r in ranked],
            ["best", "slower", "avg_higher", "unknown", "high", "severe", "no_travel"],
        )
        self.assertTrue(ranked[0]["is_recommended"])
        self.assertEqual(ranked[0]["rank"], 1)
        self.assertFalse(ranked[1]["is_recommended"])
        self.assertEqual(ranked[1]["rank"], 2)
