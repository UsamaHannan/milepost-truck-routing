from django.test import SimpleTestCase

from routing.services.risk import rank_routes


def _route(route_id, **overrides):
    route = {
        "id": route_id,
        "no_travel_miles": 0,
        "severe_miles": 0,
        "high_miles": 0,
        "average_risk": 1,
        "duration_seconds": 100,
    }
    route.update(overrides)
    return route


class RecommendTests(SimpleTestCase):
    def test_no_travel_sorts_behind_a_severe_route(self):
        ranked, recommendation = rank_routes(
            [
                _route("blocked", no_travel_miles=10, severe_miles=0, average_risk=2),
                _route("rough", severe_miles=80, average_risk=4, duration_seconds=400),
            ]
        )
        self.assertEqual(ranked[0]["id"], "rough")
        self.assertEqual(recommendation["reason"], "fewest No Travel miles")

    def test_fewest_severe_miles_win(self):
        ranked, recommendation = rank_routes(
            [
                _route("long-severe", severe_miles=40),
                _route("short-severe", severe_miles=5, duration_seconds=900),
            ]
        )
        self.assertEqual(ranked[0]["id"], "short-severe")
        self.assertEqual(recommendation["reason"], "fewest severe miles")

    def test_high_miles_break_a_severe_tie(self):
        ranked, recommendation = rank_routes(
            [
                _route("gusty", severe_miles=5, high_miles=30),
                _route("calmer", severe_miles=5, high_miles=4),
            ]
        )
        self.assertEqual(ranked[0]["id"], "calmer")
        self.assertEqual(recommendation["reason"], "fewest high miles")

    def test_average_risk_then_travel_time(self):
        by_average, average_reason = rank_routes(
            [
                _route("mixed", severe_miles=1, high_miles=1, average_risk=2.4, duration_seconds=50),
                _route("steadier", severe_miles=1, high_miles=1, average_risk=1.4, duration_seconds=90),
            ]
        )
        self.assertEqual(by_average[0]["id"], "steadier")
        self.assertEqual(average_reason["reason"], "lowest average risk")

        by_time, time_reason = rank_routes(
            [
                _route("slower", severe_miles=1, high_miles=1, average_risk=2, duration_seconds=500),
                _route("faster", severe_miles=1, high_miles=1, average_risk=2, duration_seconds=200),
            ]
        )
        self.assertEqual(by_time[0]["id"], "faster")
        self.assertEqual(time_reason["reason"], "shortest travel time")

    def test_exact_tie_keeps_the_first_route(self):
        ranked, recommendation = rank_routes([_route("a"), _route("b")])
        self.assertEqual(ranked[0]["id"], "a")
        self.assertEqual(recommendation["reason"], "tied on every rule; first route kept")
        self.assertEqual(ranked[0]["recommended"], True)
        self.assertEqual(ranked[1]["rank"], 2)
