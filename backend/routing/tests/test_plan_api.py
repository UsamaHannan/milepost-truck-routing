from django.test import SimpleTestCase
from rest_framework.test import APIClient


class PlanApiTests(SimpleTestCase):
    def setUp(self):
        self.client = APIClient()

    def test_health(self):
        response = self.client.get("/api/health")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "ok")

    def test_sample_miles_must_be_one_of_the_three_intervals(self):
        response = self.client.post(
            "/api/plan",
            {
                "origin": "Chicago, IL",
                "destination": "Detroit, MI",
                "departure": "2026-12-28T15:00:00Z",
                "load_weight_lb": 20000,
                "sample_miles": 15,
            },
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("10, 25, or 50", response.json()["error"])

    def test_origin_and_load_are_required(self):
        missing = self.client.post(
            "/api/plan",
            {"destination": "Detroit, MI", "departure": "2026-12-28T15:00:00Z", "load_weight_lb": 10},
            format="json",
        )
        self.assertEqual(missing.status_code, 400)
        bad_load = self.client.post(
            "/api/plan",
            {
                "origin": "Chicago, IL",
                "destination": "Detroit, MI",
                "departure": "2026-12-28T15:00:00Z",
                "load_weight_lb": "heavy",
            },
            format="json",
        )
        self.assertEqual(bad_load.status_code, 400)
        nan_load = self.client.post(
            "/api/plan",
            {
                "origin": "Chicago, IL",
                "destination": "Detroit, MI",
                "departure": "2026-12-28T15:00:00Z",
                "load_weight_lb": "NaN",
            },
            format="json",
        )
        self.assertEqual(nan_load.status_code, 400)

    def test_departure_in_past_is_rejected(self):
        response = self.client.post(
            "/api/plan",
            {
                "origin": "Chicago, IL",
                "destination": "Detroit, MI",
                "departure": "2020-01-01T15:00:00Z",
                "load_weight_lb": 28000,
                "sample_miles": 25,
            },
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("past", response.json()["error"].lower())
