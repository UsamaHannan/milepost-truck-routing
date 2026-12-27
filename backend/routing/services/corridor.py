"""Sample a weather grid that follows the routes instead of the whole map."""

from routing.services.sample import (
    METERS_PER_MILE,
    _cumulative_meters,
    destination_point,
    initial_bearing,
)

_SPACING_MILES = 18
_OFFSETS_MILES = (0, 12, -12, 24, -24)


def corridor_points(paths, cap=220):
    """paths is a list of (lon, lat) polylines. Returns [(lat, lon), ...]."""
    points = []
    seen = set()
    for coords in paths:
        if len(coords) < 2:
            continue
        cumulative = _cumulative_meters(coords)
        length_miles = cumulative[-1] / METERS_PER_MILE
        mile = 0.0
        while mile <= length_miles + 0.01:
            lat, lon, bearing = _along(coords, cumulative, mile * METERS_PER_MILE)
            for offset in _OFFSETS_MILES:
                if offset == 0:
                    sample_lat, sample_lon = lat, lon
                else:
                    sample_lat, sample_lon = destination_point(lat, lon, bearing + 90, offset)
                key = (round(sample_lat, 2), round(sample_lon, 2))
                if key not in seen:
                    seen.add(key)
                    points.append((sample_lat, sample_lon))
                if len(points) >= cap:
                    return points
            mile += _SPACING_MILES
    return points


def _along(coords, cumulative, target_m):
    if target_m <= 0:
        bearing = initial_bearing(coords[0], coords[1])
        return coords[0][1], coords[0][0], bearing
    if target_m >= cumulative[-1]:
        bearing = initial_bearing(coords[-2], coords[-1])
        return coords[-1][1], coords[-1][0], bearing
    for index in range(1, len(cumulative)):
        if cumulative[index] < target_m:
            continue
        span = cumulative[index] - cumulative[index - 1]
        fraction = 0.0 if span <= 0 else (target_m - cumulative[index - 1]) / span
        lon = coords[index - 1][0] + (coords[index][0] - coords[index - 1][0]) * fraction
        lat = coords[index - 1][1] + (coords[index][1] - coords[index - 1][1]) * fraction
        bearing = initial_bearing(coords[index - 1], coords[index])
        return lat, lon, bearing
    bearing = initial_bearing(coords[-2], coords[-1])
    return coords[-1][1], coords[-1][0], bearing
