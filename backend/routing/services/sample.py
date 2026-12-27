"""Place mile checkpoints and attach drive time from the routing steps."""

import math
from datetime import timedelta

METERS_PER_MILE = 1609.344
MILES_PER_DEGREE_LAT = 69.172


def haversine_meters(a, b):
    """a and b are (lon, lat) in degrees."""
    lon1, lat1, lon2, lat2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    dlon = lon2 - lon1
    dlat = lat2 - lat1
    h = (
        math.sin(dlat / 2) ** 2
        + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
    )
    return 2 * 6371000 * math.asin(min(1.0, math.sqrt(h)))


def haversine_miles(a, b):
    return haversine_meters(a, b) / METERS_PER_MILE


def destination_point(lat, lon, bearing_deg, distance_miles):
    radius = 3958.7613
    angular = distance_miles / radius
    bearing = math.radians(bearing_deg)
    lat1 = math.radians(lat)
    lon1 = math.radians(lon)
    lat2 = math.asin(
        math.sin(lat1) * math.cos(angular)
        + math.cos(lat1) * math.sin(angular) * math.cos(bearing)
    )
    lon2 = lon1 + math.atan2(
        math.sin(bearing) * math.sin(angular) * math.cos(lat1),
        math.cos(angular) - math.sin(lat1) * math.sin(lat2),
    )
    return math.degrees(lat2), math.degrees(lon2)


def initial_bearing(a, b):
    """Bearing in degrees from point a to b. Points are (lon, lat)."""
    lon1, lat1, lon2, lat2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    dlon = lon2 - lon1
    x = math.sin(dlon) * math.cos(lat2)
    y = math.cos(lat1) * math.sin(lat2) - math.sin(lat1) * math.cos(lat2) * math.cos(dlon)
    return (math.degrees(math.atan2(x, y)) + 360) % 360


def _cumulative_meters(coords):
    totals = [0.0]
    for index in range(1, len(coords)):
        totals.append(totals[-1] + haversine_meters(coords[index - 1], coords[index]))
    return totals


def _step_list(segments):
    steps = []
    for segment in segments or []:
        for step in segment.get("steps") or []:
            waypoints = step.get("way_points") or []
            if len(waypoints) < 2:
                continue
            steps.append(step)
    return steps


def build_timeline(coords, segments, summary_distance_m, summary_duration_s):
    """Return per-vertex cumulative meters and seconds along the polyline.

    Time inside each routing step follows that step's own duration, split by
    distance along the step. The whole timeline is then scaled to the route
    summary so checkpoint ETAs match the router's total drive time.
    """
    count = len(coords)
    cum_m = _cumulative_meters(coords)
    duration_at = [0.0] * count
    steps = _step_list(segments)

    if count == 1:
        return cum_m, duration_at

    if not steps:
        total = float(summary_duration_s or 0)
        span = cum_m[-1] or 1.0
        duration_at = [total * (meters / span) for meters in cum_m]
        return cum_m, duration_at

    for step in steps:
        start, end = int(step["way_points"][0]), int(step["way_points"][1])
        start = max(0, min(count - 1, start))
        end = max(0, min(count - 1, end))
        if end < start:
            start, end = end, start
        span = cum_m[end] - cum_m[start]
        step_duration = float(step.get("duration") or 0)
        base = duration_at[start]
        if end == start:
            continue
        for index in range(start, end + 1):
            if span <= 0:
                duration_at[index] = base if index == start else base + step_duration
            else:
                fraction = (cum_m[index] - cum_m[start]) / span
                duration_at[index] = base + step_duration * fraction

    for index in range(1, count):
        if duration_at[index] < duration_at[index - 1]:
            duration_at[index] = duration_at[index - 1]

    if duration_at[-1] > 0 and summary_duration_s:
        scale = float(summary_duration_s) / duration_at[-1]
        duration_at = [value * scale for value in duration_at]
    elif summary_duration_s and duration_at[-1] == 0:
        span = cum_m[-1] or 1.0
        duration_at = [float(summary_duration_s) * (meters / span) for meters in cum_m]

    if cum_m[-1] > 0 and summary_distance_m:
        scale = float(summary_distance_m) / cum_m[-1]
        cum_m = [meters * scale for meters in cum_m]
    return cum_m, duration_at


def _interpolate(coords, cum_m, duration_at, target_m):
    if target_m <= 0:
        return coords[0], 0.0
    if target_m >= cum_m[-1]:
        return coords[-1], duration_at[-1]
    for index in range(1, len(cum_m)):
        if cum_m[index] < target_m:
            continue
        span = cum_m[index] - cum_m[index - 1]
        fraction = 0.0 if span <= 0 else (target_m - cum_m[index - 1]) / span
        lon = coords[index - 1][0] + (coords[index][0] - coords[index - 1][0]) * fraction
        lat = coords[index - 1][1] + (coords[index][1] - coords[index - 1][1]) * fraction
        seconds = duration_at[index - 1] + (duration_at[index] - duration_at[index - 1]) * fraction
        return (lon, lat), seconds
    return coords[-1], duration_at[-1]


def sample_route(coords, segments, interval_miles, departure, summary_distance_m, summary_duration_s):
    """Return checkpoints every interval_miles, including the origin and destination.

    Each checkpoint ETA is departure plus the routing engine's cumulative drive
    time to that mile, interpolated inside the step that contains the point.
    """
    if len(coords) < 2:
        raise ValueError("Route geometry needs at least two points.")
    cum_m, duration_at = build_timeline(
        coords, segments, summary_distance_m, summary_duration_s
    )
    length_miles = cum_m[-1] / METERS_PER_MILE
    targets = []
    mile = 0.0
    while mile < length_miles - 0.05:
        targets.append(mile)
        mile += interval_miles
    if not targets or abs(targets[-1] - length_miles) > 0.05:
        targets.append(length_miles)

    checkpoints = []
    for target in targets:
        (lon, lat), seconds = _interpolate(coords, cum_m, duration_at, target * METERS_PER_MILE)
        eta = departure + timedelta(seconds=seconds)
        checkpoints.append(
            {
                "mile": round(target, 2),
                "lat": lat,
                "lon": lon,
                "eta": eta,
                "offset_seconds": round(seconds, 1),
            }
        )
    return checkpoints


def point_to_path_miles(point, coords):
    """Equirectangular distance in miles from a point to a polyline."""
    if not coords:
        return float("inf")
    if len(coords) == 1:
        return haversine_miles(point, coords[0])
    lat0 = point[1]
    cos_lat = math.cos(math.radians(lat0))

    def xy(coord):
        return (
            (coord[0] - point[0]) * cos_lat * MILES_PER_DEGREE_LAT,
            (coord[1] - point[1]) * MILES_PER_DEGREE_LAT,
        )

    best = float("inf")
    for index in range(1, len(coords)):
        ax, ay = xy(coords[index - 1])
        bx, by = xy(coords[index])
        dx, dy = bx - ax, by - ay
        if dx == 0 and dy == 0:
            distance = math.hypot(ax, ay)
        else:
            t = max(0.0, min(1.0, (-ax * dx + -ay * dy) / (dx * dx + dy * dy)))
            distance = math.hypot(ax + t * dx, ay + t * dy)
        if distance < best:
            best = distance
    return best


def paths_overlap(candidate, existing, threshold_miles=1.0, sample_count=40):
    """Share of candidate samples that sit close to an existing path."""
    if len(candidate) < 2 or len(existing) < 2:
        return 1.0
    step = max(1, len(candidate) // sample_count)
    samples = candidate[::step]
    if candidate[-1] != samples[-1]:
        samples.append(candidate[-1])
    near = sum(1 for point in samples if point_to_path_miles(point, existing) <= threshold_miles)
    return near / len(samples)


def simplify_latlon(coords, limit=700):
    """coords are (lon, lat). Return [[lat, lon], ...] thinned for the map."""
    if len(coords) <= limit:
        chosen = coords
    else:
        stride = math.ceil(len(coords) / limit)
        chosen = list(coords[::stride])
        if chosen[-1] != coords[-1]:
            chosen.append(coords[-1])
    return [[lat, lon] for lon, lat in chosen]
