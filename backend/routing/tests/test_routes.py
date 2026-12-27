from unittest.mock import MagicMock, patch

from django.test import SimpleTestCase, override_settings

from routing.services.errors import RoutingError
from routing.services.routes import (
    _decode_polyline6,
    _directions,
    _normalize_osrm,
    _normalize_valhalla,
    fetch_three_routes,
)


def _encode_polyline6(coords):
    """Encode [[lon, lat], ...] into a Valhalla precision-6 polyline for tests."""
    out = []
    prev_lat = 0
    prev_lon = 0
    for lon, lat in coords:
        ilat = round(lat * 1e6)
        ilon = round(lon * 1e6)
        for delta in (ilat - prev_lat, ilon - prev_lon):
            value = ~(delta << 1) if delta < 0 else (delta << 1)
            while value >= 0x20:
                out.append(chr((0x20 | (value & 0x1F)) + 63))
                value >>= 5
            out.append(chr(value + 63))
        prev_lat = ilat
        prev_lon = ilon
    return "".join(out)


class RouteRequestTests(SimpleTestCase):
    @override_settings(ORS_API_KEY="test-key")
    @patch("routing.services.routes.requests.post")
    def test_requests_three_alternatives_and_uses_metric_tonnes(self, mock_post):
        response = MagicMock()
        response.status_code = 200
        response.json.return_value = {
            "features": [
                {
                    "geometry": {"type": "LineString", "coordinates": [[0, 0], [1, 1]]},
                    "properties": {"summary": {"distance": 1000, "duration": 100}, "segments": []},
                }
            ]
        }
        mock_post.return_value = response

        _directions([[0, 0], [1, 1]], alternatives=True, load_lb=44092.45)

        sent_body = mock_post.call_args.kwargs["json"]
        self.assertEqual(sent_body["alternative_routes"]["target_count"], 3)
        self.assertAlmostEqual(
            sent_body["options"]["profile_params"]["restrictions"]["weight"],
            20.0,
            places=2,
        )

    def test_decode_polyline6_and_normalize_valhalla(self):
        coords = [[-87.6298, 41.8781], [-87.0, 41.9], [-86.0, 42.0]]
        encoded = _encode_polyline6(coords)
        decoded = _decode_polyline6(encoded)
        for got, expected in zip(decoded, coords):
            self.assertAlmostEqual(got[0], expected[0], places=6)
            self.assertAlmostEqual(got[1], expected[1], places=6)

        trip = {
            "summary": {"length": 100.0, "time": 5400.0},
            "legs": [
                {
                    "shape": encoded,
                    "maneuvers": [
                        {"time": 1800, "length": 35, "begin_shape_index": 0, "end_shape_index": 1},
                        {"time": 3600, "length": 65, "begin_shape_index": 1, "end_shape_index": 2},
                    ],
                }
            ],
        }
        normalized = _normalize_valhalla(trip)
        self.assertEqual(len(normalized["coordinates"]), 3)
        self.assertAlmostEqual(normalized["distance_m"], 160934.4, places=1)
        self.assertEqual(normalized["duration_s"], 5400.0)
        steps = normalized["segments"][0]["steps"]
        self.assertEqual(steps[0]["way_points"], [0, 1])
        self.assertEqual(steps[1]["way_points"], [1, 2])

    @override_settings(ORS_API_KEY="")
    @patch("routing.services.routes._valhalla_directions")
    def test_keyless_mode_prefers_valhalla_truck_routing(self, mock_valhalla):
        def make_trip(lat_offset):
            coords = [
                [-87.6 + i * 0.2, 41.8 + lat_offset * (1 - abs(i - 5) / 5)]
                for i in range(11)
            ]
            return {
                "summary": {"length": 120.0, "time": 7200.0},
                "legs": [
                    {
                        "shape": _encode_polyline6(coords),
                        "maneuvers": [
                            {"time": 7200, "length": 120, "begin_shape_index": 0, "end_shape_index": 10}
                        ],
                    }
                ],
            }

        mock_valhalla.return_value = [make_trip(0.0), make_trip(0.6), make_trip(-0.6)]
        routes = fetch_three_routes(
            {"lat": 41.8, "lon": -87.6},
            {"lat": 41.8, "lon": -85.6},
            35000,
        )
        self.assertEqual(len(routes), 3)
        mock_valhalla.assert_called_once()

    @override_settings(ORS_API_KEY="test-key")
    @patch("routing.services.routes._osrm_directions")
    @patch("routing.services.routes._valhalla_directions")
    @patch("routing.services.routes._directions")
    def test_ors_failure_falls_back_to_keyless_router(
        self, mock_ors, mock_valhalla, mock_osrm
    ):
        mock_ors.side_effect = RoutingError(
            "Request parameters exceed the server configuration limits. "
            "The approximated route distance must not be greater than 6000000.0 meters.",
            status=502,
        )

        def make_trip(lat_offset):
            coords = [
                [-87.6 + i * 0.2, 41.8 + lat_offset * (1 - abs(i - 5) / 5)]
                for i in range(11)
            ]
            return {
                "summary": {"length": 120.0, "time": 7200.0},
                "legs": [
                    {
                        "shape": _encode_polyline6(coords),
                        "maneuvers": [
                            {
                                "time": 7200,
                                "length": 120,
                                "begin_shape_index": 0,
                                "end_shape_index": 10,
                            }
                        ],
                    }
                ],
            }

        mock_valhalla.return_value = [make_trip(0.0), make_trip(0.6), make_trip(-0.6)]
        routes = fetch_three_routes(
            {"lat": 41.8, "lon": -87.6},
            {"lat": 41.8, "lon": -85.6},
            35000,
        )
        self.assertEqual(len(routes), 3)
        mock_valhalla.assert_called_once()
        mock_osrm.assert_not_called()

    @override_settings(ORS_API_KEY="test-key")
    @patch("routing.services.routes._osrm_directions")
    @patch("routing.services.routes._valhalla_directions")
    @patch("routing.services.routes._directions")
    def test_over_limit_trip_reports_clear_message(
        self, mock_ors, mock_valhalla, mock_osrm
    ):
        mock_ors.side_effect = RoutingError(
            "Request parameters exceed the server configuration limits. "
            "The approximated route distance must not be greater than 6000000.0 meters.",
            status=502,
        )
        mock_valhalla.side_effect = RoutingError("Truck routing failed (400).", status=502)
        mock_osrm.side_effect = RoutingError("Routing failed (400).", status=502)

        with self.assertRaises(RoutingError) as caught:
            fetch_three_routes(
                {"lat": 61.2, "lon": -149.9},
                {"lat": 25.8, "lon": -80.2},
                35000,
            )
        self.assertIn("longer than the routing service supports", caught.exception.message)
        self.assertEqual(caught.exception.status, 422)

    def test_normalize_osrm_preserves_exact_step_waypoints(self):
        osrm_route = {
            "distance": 5000,
            "duration": 300,
            "legs": [
                {
                    "steps": [
                        {
                            "distance": 2000,
                            "duration": 120,
                            "geometry": {"coordinates": [[-87.6, 41.8], [-87.4, 41.8]]},
                        },
                        {
                            "distance": 3000,
                            "duration": 180,
                            "geometry": {"coordinates": [[-87.4, 41.8], [-87.1, 41.9]]},
                        },
                    ]
                }
            ],
        }
        normalized = _normalize_osrm(osrm_route)
        self.assertEqual(len(normalized["coordinates"]), 3)
        steps = normalized["segments"][0]["steps"]
        self.assertEqual(steps[0]["way_points"], [0, 1])
        self.assertEqual(steps[1]["way_points"], [1, 2])
        self.assertEqual(steps[0]["duration"], 120.0)
        self.assertEqual(steps[1]["duration"], 180.0)
