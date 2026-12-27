from datetime import datetime, timedelta, timezone

from django.test import SimpleTestCase

from routing.services.corridor import corridor_points
from routing.services.errors import RoutingError
from routing.services.weather import HourlySeries, precip_to_inches, wind_to_mph


class UnitTests(SimpleTestCase):
    def test_wind_units(self):
        self.assertEqual(wind_to_mph(10, "mp/h"), 10)
        self.assertEqual(wind_to_mph(None, "mph"), 0)
        self.assertAlmostEqual(wind_to_mph(100, "km/h"), 62.1371, places=3)
        self.assertAlmostEqual(wind_to_mph(10, "m/s"), 22.36936, places=3)

    def test_precip_units(self):
        self.assertEqual(precip_to_inches(0.2, "inch"), 0.2)
        self.assertAlmostEqual(precip_to_inches(25.4, "mm"), 1.0, places=4)
        self.assertAlmostEqual(precip_to_inches(2.54, "cm"), 1.0, places=4)

    def test_nearest_hour_and_window(self):
        start = datetime(2026, 1, 1, tzinfo=timezone.utc)
        times = [start + timedelta(hours=index) for index in range(6)]
        series = HourlySeries(times, [1, 2, 3, 4, 5, 6], [0] * 6, [0] * 6)
        reading = series.nearest(datetime(2026, 1, 1, 2, 20, tzinfo=timezone.utc))[1]
        self.assertEqual(reading["wind_mph"], 3)
        with self.assertRaises(RoutingError):
            series.nearest(datetime(2026, 1, 3, tzinfo=timezone.utc))


class CorridorTests(SimpleTestCase):
    def test_grid_follows_the_path_and_respects_the_cap(self):
        coords = [[index * 0.5, 40.0] for index in range(20)]
        points = corridor_points([coords], cap=30)
        self.assertGreater(len(points), 5)
        self.assertLessEqual(len(points), 30)
        self.assertTrue(all(30 < lat < 50 for lat, _lon in points))
