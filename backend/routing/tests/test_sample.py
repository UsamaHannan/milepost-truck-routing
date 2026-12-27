from datetime import datetime, timezone

from django.test import SimpleTestCase

from routing.services.sample import sample_route


def _equator_line():
    return [[index / 10, 0.0] for index in range(0, 11)]


class SampleTests(SimpleTestCase):
    def test_checkpoints_follow_the_interval_and_router_time(self):
        coords = _equator_line()
        duration = 7200
        segments = [{"steps": [{"duration": duration, "distance": 1, "way_points": [0, 10]}]}]
        departure = datetime(2026, 12, 27, 15, 0, tzinfo=timezone.utc)
        points = sample_route(coords, segments, 10, departure, None, duration)

        self.assertEqual(points[0]["mile"], 0)
        self.assertEqual(points[0]["eta"], departure)
        self.assertAlmostEqual(points[1]["mile"], 10, delta=0.05)
        self.assertGreater(points[-1]["mile"], 60)
        fraction = points[1]["mile"] / points[-1]["mile"]
        self.assertAlmostEqual(points[1]["offset_seconds"], duration * fraction, delta=1)
        driven = (points[1]["eta"] - departure).total_seconds()
        self.assertAlmostEqual(driven, points[1]["offset_seconds"], delta=0.05)
        self.assertLess(points[-1]["offset_seconds"], duration + 1)

    def test_coarser_intervals_produce_fewer_checkpoints(self):
        coords = _equator_line()
        segments = [{"steps": [{"duration": 3600, "distance": 1, "way_points": [0, 10]}]}]
        departure = datetime(2026, 12, 27, tzinfo=timezone.utc)
        fine = sample_route(coords, segments, 10, departure, None, 3600)
        medium = sample_route(coords, segments, 25, departure, None, 3600)
        coarse = sample_route(coords, segments, 50, departure, None, 3600)
        self.assertGreater(len(fine), len(medium))
        self.assertGreater(len(medium), len(coarse))
        self.assertEqual(coarse[0]["mile"], 0)
        self.assertGreater(coarse[-1]["mile"], 50)

    def test_zero_span_step_keeps_its_duration(self):
        coords = [[0.0, 0.0], [0.0, 0.0], [0.5, 0.0]]
        segments = [
            {
                "steps": [
                    {"duration": 600, "distance": 0, "way_points": [0, 1]},
                    {"duration": 1800, "distance": 1, "way_points": [1, 2]},
                ]
            }
        ]
        departure = datetime(2026, 12, 27, 15, 0, tzinfo=timezone.utc)
        points = sample_route(coords, segments, 50, departure, None, 2400)
        self.assertEqual(points[0]["offset_seconds"], 0.0)
        self.assertAlmostEqual(points[-1]["offset_seconds"], 2400.0, delta=0.1)
