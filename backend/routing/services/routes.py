"""Fetch three distinct truck routes.

Provider order:
1. OpenRouteService ``driving-hgv`` when ``ORS_API_KEY`` is configured.
2. Keyless Valhalla public instance with ``costing: "truck"`` and load weight.
3. Keyless OSRM ``driving`` as a fallback only if Valhalla is unavailable.
"""

import requests
from django.conf import settings

from routing.services.errors import RoutingError
from routing.services.sample import (
    METERS_PER_MILE,
    _cumulative_meters,
    destination_point,
    initial_bearing,
    paths_overlap,
)

DIRECTIONS_URL = "https://api.heigit.org/openrouteservice/v2/directions/driving-hgv/geojson"
VALHALLA_URL = "https://valhalla1.openstreetmap.de/route"
OSRM_URL = "https://router.project-osrm.org/route/v1/driving"
USER_AGENT = "MilepostTruckRouting/1.0"
_LB_PER_METRIC_TONNE = 2204.62262


def fetch_three_routes(origin, destination, load_lb):
    coords = [
        [origin["lon"], origin["lat"]],
        [destination["lon"], destination["lat"]],
    ]
    routes, provider, first_error = _initial_routes(coords, load_lb)

    if len(routes) == 3:
        return routes
    if not routes:
        if first_error is not None and "server configuration limits" in first_error.message:
            raise RoutingError(
                "This trip is longer than the routing service supports "
                "(about 3,700 mi / 6,000 km). Check the spelling of both places and use "
                "'City, STATE' such as 'Detroit, MI', or choose a shorter origin and destination.",
                status=422,
            )
        raise first_error or RoutingError(
            "No truck route was found between these places.", status=422
        )

    base = routes[0]["coordinates"]
    for offset in (15, 40, 80):
        for sign in (1, -1):
            via = _offset_via(base, offset * sign)
            if via is None:
                continue
            via_coords = [coords[0], via, coords[1]]
            try:
                via_raw, normalizer = _fetch_via(provider, via_coords, load_lb)
            except RoutingError:
                continue
            for item in via_raw:
                normalized = normalizer(item)
                if normalized and _is_distinct(normalized["coordinates"], routes):
                    routes.append(normalized)
                if len(routes) == 3:
                    return routes

    found = len(routes)
    raise RoutingError(
        f"Only {found} distinct truck route{'s' if found != 1 else ''} "
        "could be found. Choose another origin or destination so three options can be compared.",
        status=422,
    )


def _initial_routes(coords, load_lb):
    """Try each router in turn until one returns at least one route."""
    providers = []
    if settings.ORS_API_KEY:
        providers.append(("ors", lambda: _directions(coords, True, load_lb), _normalize_ors))
    providers.append(
        ("valhalla", lambda: _valhalla_directions(coords, True, load_lb), _normalize_valhalla)
    )
    providers.append(("osrm", lambda: _osrm_directions(coords, True), _normalize_osrm))

    first_error = None
    for name, fetch, normalizer in providers:
        try:
            routes = _collect_initial(fetch(), normalizer)
        except RoutingError as exc:
            if first_error is None:
                first_error = exc
            continue
        if routes:
            return routes, name, first_error
    return [], None, first_error


def _fetch_via(provider, via_coords, load_lb):
    if provider == "ors":
        return _directions(via_coords, alternatives=False, load_lb=load_lb), _normalize_ors
    if provider == "valhalla":
        return (
            _valhalla_directions(via_coords, alternatives=False, load_lb=load_lb),
            _normalize_valhalla,
        )
    return _osrm_directions(via_coords, alternatives=False), _normalize_osrm


def _collect_initial(items, normalizer):
    routes = []
    first = None
    for item in items:
        normalized = normalizer(item)
        if not normalized:
            continue
        if first is None:
            first = normalized
        if _is_distinct(normalized["coordinates"], routes):
            routes.append(normalized)
        if len(routes) == 3:
            return routes
    if not routes and first is not None:
        routes.append(first)
    return routes


def _is_distinct(geometry, routes):
    return all(paths_overlap(geometry, route["coordinates"]) < 0.65 for route in routes)


def _offset_via(coords, signed_miles):
    """A waypoint beside the midpoint, perpendicular to the road, as [lon, lat]."""
    if len(coords) < 2:
        return None
    cumulative = _cumulative_meters(coords)
    if cumulative[-1] <= 0:
        return None
    target = cumulative[-1] * 0.5
    for index in range(1, len(cumulative)):
        if cumulative[index] < target:
            continue
        span = cumulative[index] - cumulative[index - 1]
        fraction = 0.0 if span <= 0 else (target - cumulative[index - 1]) / span
        lon = coords[index - 1][0] + (coords[index][0] - coords[index - 1][0]) * fraction
        lat = coords[index - 1][1] + (coords[index][1] - coords[index - 1][1]) * fraction
        bearing = initial_bearing(coords[index - 1], coords[index])
        side = 90 if signed_miles >= 0 else -90
        via_lat, via_lon = destination_point(lat, lon, bearing + side, abs(signed_miles))
        return [via_lon, via_lat]
    return None


def _geometry(feature):
    geometry = feature.get("geometry") or {}
    coords = geometry.get("coordinates") or []
    if geometry.get("type") != "LineString" or len(coords) < 2:
        return None
    return coords


def _normalize_ors(feature):
    geometry = _geometry(feature)
    if not geometry:
        return None
    props = feature.get("properties") or {}
    summary = props.get("summary") or {}
    return {
        "coordinates": geometry,
        "segments": props.get("segments") or [],
        "distance_m": float(summary.get("distance") or 0),
        "duration_s": float(summary.get("duration") or 0),
    }


def _decode_polyline6(encoded):
    """Decode a Valhalla precision-6 polyline into [[lon, lat], ...]."""
    coords = []
    index = 0
    lat = 0
    lon = 0
    length = len(encoded)
    while index < length:
        for is_lon in (False, True):
            shift = 0
            result = 0
            while True:
                if index >= length:
                    return coords
                byte = ord(encoded[index]) - 63
                index += 1
                result |= (byte & 0x1F) << shift
                shift += 5
                if byte < 0x20:
                    break
            delta = ~(result >> 1) if (result & 1) else (result >> 1)
            if is_lon:
                lon += delta
            else:
                lat += delta
        coords.append([lon / 1e6, lat / 1e6])
    return coords


def _normalize_valhalla(trip):
    """Convert a Valhalla trip object into the shared route dict."""
    coords = []
    segments = []
    for leg in trip.get("legs") or []:
        shape = leg.get("shape") or ""
        leg_coords = _decode_polyline6(shape)
        if not leg_coords:
            continue
        if not coords:
            offset = 0
            coords.extend(leg_coords)
        elif coords[-1] == leg_coords[0]:
            offset = len(coords) - 1
            coords.extend(leg_coords[1:])
        else:
            offset = len(coords)
            coords.extend(leg_coords)
        steps = []
        max_index = len(coords) - 1
        for maneuver in leg.get("maneuvers") or []:
            start_idx = max(0, min(max_index, offset + int(maneuver.get("begin_shape_index") or 0)))
            end_idx = max(start_idx, min(max_index, offset + int(maneuver.get("end_shape_index") or 0)))
            steps.append(
                {
                    "duration": float(maneuver.get("time") or 0),
                    "distance": float(maneuver.get("length") or 0) * METERS_PER_MILE,
                    "way_points": [start_idx, end_idx],
                }
            )
        if steps:
            segments.append({"steps": steps})
    if len(coords) < 2:
        return None
    summary = trip.get("summary") or {}
    return {
        "coordinates": coords,
        "segments": segments,
        "distance_m": float(summary.get("length") or 0) * METERS_PER_MILE,
        "duration_s": float(summary.get("time") or 0),
    }


def _valhalla_directions(coordinates, alternatives, load_lb):
    locations = [
        {"lat": float(lat), "lon": float(lon), "type": "break"}
        for lon, lat in coordinates
    ]
    tonnes = round(float(load_lb) / _LB_PER_METRIC_TONNE, 2)
    truck_options = {}
    if tonnes > 0:
        truck_options["weight"] = tonnes
    body = {
        "locations": locations,
        "costing": "truck",
        "costing_options": {"truck": truck_options},
        "directions_options": {"units": "miles"},
    }
    if alternatives:
        body["alternates"] = 2
    try:
        response = requests.post(
            VALHALLA_URL,
            json=body,
            headers={"User-Agent": USER_AGENT, "Content-Type": "application/json"},
            timeout=30,
        )
        if response.status_code == 400 and "weight" in truck_options:
            truck_options.pop("weight")
            response = requests.post(
                VALHALLA_URL,
                json=body,
                headers={"User-Agent": USER_AGENT, "Content-Type": "application/json"},
                timeout=30,
            )
    except requests.RequestException as exc:
        raise RoutingError(f"Truck routing failed: {exc}", status=502) from exc
    if response.status_code != 200:
        raise RoutingError(f"Truck routing failed ({response.status_code}).", status=502)
    payload = response.json()
    trips = []
    if payload.get("trip"):
        trips.append(payload["trip"])
    for alt in payload.get("alternates") or []:
        if isinstance(alt, dict) and alt.get("trip"):
            trips.append(alt["trip"])
    if not trips:
        raise RoutingError("The routing service returned no truck route.", status=502)
    return trips


def _normalize_osrm(route):
    """Convert an OSRM route object into the same shape as _normalize_ors."""
    coords = []
    segments = []
    for leg in route.get("legs") or []:
        steps = []
        for step in leg.get("steps") or []:
            step_coords = (step.get("geometry") or {}).get("coordinates") or []
            if not step_coords:
                continue
            if not coords:
                start_idx = 0
                coords.extend(step_coords)
            else:
                start_idx = len(coords) - 1
                first_new = step_coords[0]
                if coords[-1] == first_new:
                    coords.extend(step_coords[1:])
                else:
                    coords.extend(step_coords)
            end_idx = len(coords) - 1
            steps.append(
                {
                    "duration": float(step.get("duration") or 0),
                    "distance": float(step.get("distance") or 0),
                    "way_points": [start_idx, end_idx],
                }
            )
        if steps:
            segments.append({"steps": steps})

    if len(coords) < 2:
        fallback = (route.get("geometry") or {}).get("coordinates") or []
        if len(fallback) < 2:
            return None
        coords = fallback
        segments = []

    return {
        "coordinates": coords,
        "segments": segments,
        "distance_m": float(route.get("distance") or 0),
        "duration_s": float(route.get("duration") or 0),
    }


def _osrm_directions(coordinates, alternatives):
    coord_path = ";".join(f"{lon:.6f},{lat:.6f}" for lon, lat in coordinates)
    params = {
        "alternatives": "3" if alternatives else "false",
        "steps": "true",
        "overview": "full",
        "geometries": "geojson",
    }
    try:
        response = requests.get(
            f"{OSRM_URL}/{coord_path}",
            params=params,
            headers={"User-Agent": USER_AGENT},
            timeout=30,
        )
    except requests.RequestException as exc:
        raise RoutingError(f"Routing failed: {exc}", status=502) from exc
    if response.status_code != 200:
        raise RoutingError(f"Routing failed ({response.status_code}).", status=502)
    payload = response.json()
    if payload.get("code") != "Ok":
        raise RoutingError(payload.get("message") or "No route found.", status=422)
    routes = payload.get("routes") or []
    if not routes:
        raise RoutingError("The routing service returned no route.", status=502)
    return routes


def _directions(coordinates, alternatives, load_lb):
    api_key = settings.ORS_API_KEY
    if not api_key:
        raise RoutingError(
            "ORS_API_KEY is not set. Add it to backend/.env and restart the API."
        )
    body = {"coordinates": coordinates, "instructions": True}
    if alternatives:
        body["alternative_routes"] = {
            "target_count": 3,
            "share_factor": 0.6,
            "weight_factor": 1.6,
        }
    tons = round(float(load_lb) / _LB_PER_METRIC_TONNE, 2)
    if tons > 0:
        body["options"] = {
            "vehicle_type": "hgv",
            "profile_params": {"restrictions": {"weight": tons}},
        }
    response = _post(api_key, body)
    if response.status_code == 400 and "options" in body:
        body.pop("options")
        response = _post(api_key, body)
    if response.status_code == 400 and "alternative_routes" in body:
        body.pop("alternative_routes")
        response = _post(api_key, body)
    if response.status_code != 200:
        raise RoutingError(_error_message(response), status=502)
    features = response.json().get("features") or []
    if not features:
        raise RoutingError("The routing service returned no route.", status=502)
    return features


def _post(api_key, body):
    try:
        return requests.post(
            DIRECTIONS_URL,
            json=body,
            headers={"Authorization": api_key, "Content-Type": "application/json"},
            timeout=40,
        )
    except requests.RequestException as exc:
        raise RoutingError(f"Routing failed: {exc}", status=502) from exc


def _error_message(response):
    try:
        body = response.json()
    except ValueError:
        return f"Routing failed ({response.status_code})."
    error = body.get("error")
    if isinstance(error, dict) and error.get("message"):
        return error["message"]
    if isinstance(error, str):
        return error
    return f"Routing failed ({response.status_code})."
