"""Turn a trip request into scored routes, a recommendation, and a heatmap."""

import math
from datetime import datetime, timedelta, timezone

from routing.services.corridor import corridor_points
from routing.services.errors import RoutingError
from routing.services.geocode import geocode
from routing.services.risk import classify_checkpoint, rank_routes, summarize_checkpoints
from routing.services.routes import fetch_three_routes
from routing.services.sample import METERS_PER_MILE, haversine_miles, sample_route, simplify_latlon
from routing.services.weather import fetch_forecast, forecast_window

_ROUTE_IDS = ("route-a", "route-b", "route-c")
_HEATMAP_HOURS = 49


def build_plan(data):
    origin_text, destination_text, departure, load_lb, sample_miles = _parse(data)
    origin = geocode(origin_text)
    destination = geocode(destination_text)
    if haversine_miles((origin["lon"], origin["lat"]), (destination["lon"], destination["lat"])) < 1:
        raise RoutingError("Origin and destination are too close to compare routes.")

    raw_routes = fetch_three_routes(origin, destination, load_lb)
    drafted = []
    for index, raw in enumerate(raw_routes):
        checkpoints = sample_route(
            raw["coordinates"],
            raw["segments"],
            sample_miles,
            departure,
            raw["distance_m"] or None,
            raw["duration_s"],
        )
        drafted.append({"raw": raw, "checkpoints": checkpoints, "id": _ROUTE_IDS[index]})

    now = datetime.now(timezone.utc)
    grid = corridor_points([item["raw"]["coordinates"] for item in drafted])
    weather_points = [(point["lat"], point["lon"]) for item in drafted for point in item["checkpoints"]]
    weather_points.extend(grid)
    longest_hours = max(item["raw"]["duration_s"] for item in drafted) / 3600
    start, end = forecast_window(now, departure, extra_hours=longest_hours + 3)
    series_by_cell = fetch_forecast(weather_points, start, end)
    anchor_series = next(iter(series_by_cell.values()))
    anchor_index, _reading = anchor_series.nearest(now)
    if anchor_index + _HEATMAP_HOURS > len(anchor_series.times):
        raise RoutingError(
            "The forecast does not cover the next 48 hours.",
            status=422,
        )
    anchor_time = anchor_series.times[anchor_index]

    scored = []
    for item in drafted:
        public_points = []
        for checkpoint in item["checkpoints"]:
            reading = _reading_at(series_by_cell, checkpoint["lat"], checkpoint["lon"], checkpoint["eta"])
            classified = classify_checkpoint(
                reading["wind_mph"],
                reading["rain_in_hr"],
                reading["snow_in_hr"],
                load_lb,
            )
            public_points.append(
                {
                    "mile": checkpoint["mile"],
                    "lat": round(checkpoint["lat"], 5),
                    "lon": round(checkpoint["lon"], 5),
                    "eta": _iso(checkpoint["eta"]),
                    "offset_seconds": checkpoint["offset_seconds"],
                    **classified,
                }
            )
        totals = summarize_checkpoints(public_points)
        distance_miles = (item["raw"]["distance_m"] / METERS_PER_MILE) or public_points[-1]["mile"]
        duration_seconds = item["raw"]["duration_s"] or public_points[-1]["offset_seconds"]
        scored.append(
            {
                "id": item["id"],
                "distance_miles": round(distance_miles, 1),
                "duration_seconds": round(duration_seconds, 1),
                "duration_label": _format_duration(duration_seconds),
                "geometry": simplify_latlon(item["raw"]["coordinates"]),
                "checkpoints": public_points,
                **{key: round(value, 2) if key != "average_risk" else round(value, 3) for key, value in totals.items()},
            }
        )

    ranked, recommendation = rank_routes(scored)
    heatmap_points = []
    hour_times = anchor_series.times[anchor_index : anchor_index + _HEATMAP_HOURS]
    for lat, lon in grid:
        risks = []
        cell = series_by_cell[(round(lat, 2), round(lon, 2))]
        for stamp in hour_times:
            _index, reading = cell.nearest(stamp)
            risks.append(
                classify_checkpoint(
                    reading["wind_mph"],
                    reading["rain_in_hr"],
                    reading["snow_in_hr"],
                    load_lb,
                )["risk_score"]
            )
        heatmap_points.append(
            {"lat": round(lat, 4), "lon": round(lon, 4), "risk": risks}
        )

    return {
        "origin": origin,
        "destination": destination,
        "departure": _iso(departure),
        "load_weight_lb": load_lb,
        "sample_miles": sample_miles,
        "recommendation": recommendation,
        "routes": ranked,
        "heatmap": {
            "anchor": _iso(anchor_time),
            "hours": _HEATMAP_HOURS,
            "points": heatmap_points,
        },
    }


def _reading_at(series_by_cell, lat, lon, moment):
    key = (round(float(lat), 2), round(float(lon), 2))
    series = series_by_cell.get(key)
    if series is None:
        raise RoutingError("Weather was missing for a checkpoint.", status=502)
    _index, reading = series.nearest(moment)
    return reading


def _parse(data):
    if not isinstance(data, dict):
        raise RoutingError("Request body must be a JSON object.")
    origin = str(data.get("origin") or "").strip()
    destination = str(data.get("destination") or "").strip()
    if not origin or not destination:
        raise RoutingError("Origin and destination are required.")
    try:
        sample_miles = int(data.get("sample_miles", 10))
    except (TypeError, ValueError):
        raise RoutingError("sample_miles must be 10, 25, or 50.")
    if sample_miles not in {10, 25, 50}:
        raise RoutingError("sample_miles must be 10, 25, or 50.")
    try:
        load_lb = float(data.get("load_weight_lb"))
    except (TypeError, ValueError):
        raise RoutingError("Load weight must be a number of pounds.")
    if not math.isfinite(load_lb) or load_lb < 0 or load_lb > 200000:
        raise RoutingError("Load weight must be between 0 and 200,000 lb.")
    departure = _parse_departure(data.get("departure"))
    return origin, destination, departure, load_lb, sample_miles


def _parse_departure(value):
    if not value or not isinstance(value, str):
        raise RoutingError("Departure date and time are required.")
    text = value.strip().replace("Z", "+00:00")
    try:
        stamp = datetime.fromisoformat(text)
    except ValueError as exc:
        raise RoutingError("Departure must be an ISO date and time.") from exc
    if stamp.tzinfo is None:
        stamp = stamp.replace(tzinfo=timezone.utc)
    stamp = stamp.astimezone(timezone.utc)
    now = datetime.now(timezone.utc)
    if stamp < now - timedelta(hours=6):
        raise RoutingError("Departure is too far in the past for the hourly forecast.")
    if stamp > now + timedelta(days=7):
        raise RoutingError("Departure must be within the next 7 days.")
    return stamp


def _iso(moment):
    return moment.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def _format_duration(seconds):
    total = int(round(seconds))
    hours, remainder = divmod(total, 3600)
    minutes = remainder // 60
    if hours and minutes:
        return f"{hours} h {minutes} min"
    if hours:
        return f"{hours} h"
    return f"{minutes} min"
