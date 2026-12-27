from django.test import SimpleTestCase

from routing.services.risk import (
    band_rain,
    band_snow,
    band_wind,
    classify_checkpoint,
    summarize_checkpoints,
)


class BandTests(SimpleTestCase):
    def test_wind_boundaries(self):
        self.assertEqual(band_wind(24.9), "low")
        self.assertEqual(band_wind(25), "moderate")
        self.assertEqual(band_wind(34), "moderate")
        self.assertEqual(band_wind(34.9), "moderate")
        self.assertEqual(band_wind(35), "high")
        self.assertEqual(band_wind(44), "high")
        self.assertEqual(band_wind(45), "severe")
        self.assertEqual(band_wind(54), "severe")
        self.assertEqual(band_wind(54.9), "severe")
        self.assertEqual(band_wind(55), "no_travel")

    def test_rain_boundaries(self):
        self.assertEqual(band_rain(0.09), "low")
        self.assertEqual(band_rain(0.10), "moderate")
        self.assertEqual(band_rain(0.249), "moderate")
        self.assertEqual(band_rain(0.25), "high")
        self.assertEqual(band_rain(0.49), "high")
        self.assertEqual(band_rain(0.50), "severe")
        self.assertEqual(band_rain(1.00), "severe")
        self.assertEqual(band_rain(1.01), "no_travel")

    def test_snow_boundaries(self):
        self.assertEqual(band_snow(0.49), "low")
        self.assertEqual(band_snow(0.5), "moderate")
        self.assertEqual(band_snow(0.99), "moderate")
        self.assertEqual(band_snow(1.0), "high")
        self.assertEqual(band_snow(1.99), "high")
        self.assertEqual(band_snow(2.0), "severe")
        self.assertEqual(band_snow(3.0), "severe")
        self.assertEqual(band_snow(3.1), "no_travel")


class LoadTests(SimpleTestCase):
    def test_high_wind_is_no_travel_for_any_load(self):
        result = classify_checkpoint(55, 0, 0, 1)
        self.assertEqual(result["risk"], "no_travel")
        self.assertIn("any load", result["load_note"])

    def test_severe_wind_becomes_no_travel_only_above_30000(self):
        at_limit = classify_checkpoint(54, 0, 0, 30000)
        over = classify_checkpoint(45, 0, 0, 30001)
        self.assertEqual(at_limit["risk"], "severe")
        self.assertIsNone(at_limit["load_note"])
        self.assertEqual(over["risk"], "no_travel")

    def test_high_wind_becomes_severe_only_above_40000(self):
        at_limit = classify_checkpoint(35, 0, 0, 40000)
        over = classify_checkpoint(44, 0, 0, 40001)
        below_band = classify_checkpoint(34.9, 0, 0, 80000)
        self.assertEqual(at_limit["risk"], "high")
        self.assertEqual(over["risk"], "severe")
        self.assertEqual(over["load_note"] is not None, True)
        self.assertEqual(below_band["risk"], "moderate")

    def test_worst_condition_wins(self):
        result = classify_checkpoint(10, 0.8, 0, 1000)
        self.assertEqual(result["risk"], "severe")
        self.assertEqual(result["driver"], "rain")


class MileTests(SimpleTestCase):
    def test_interval_uses_the_worse_endpoint(self):
        checkpoints = [
            {"mile": 0, "risk": "low", "risk_score": 1},
            {"mile": 10, "risk": "severe", "risk_score": 4},
            {"mile": 25, "risk": "low", "risk_score": 1},
        ]
        totals = summarize_checkpoints(checkpoints)
        self.assertEqual(totals["severe_miles"], 25)
        self.assertEqual(totals["low_miles"], 0)
        self.assertAlmostEqual(totals["average_risk"], 2.0)
