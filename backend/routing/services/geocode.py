import requests
from django.conf import settings

from routing.services.errors import RoutingError

ORS_GEOCODE_URL = "https://api.openrouteservice.org/geocode/search"
NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"
OPEN_METEO_GEO_URL = "https://geocoding-api.open-meteo.com/v1/search"
USER_AGENT = "MilepostTruckRouting/1.0"

_CACHE = {}


def geocode(text):
    query = (text or "").strip()
    if not query:
        raise RoutingError("Origin and destination are required.")

    cache_key = query.lower()
    if cache_key in _CACHE:
        return dict(_CACHE[cache_key])

    api_key = settings.ORS_API_KEY
    if api_key:
        result = _geocode_ors(query, api_key)
    else:
        result = _geocode_keyless(query)

    if len(_CACHE) < 256:
        _CACHE[cache_key] = dict(result)
    return result


def _geocode_ors(query, api_key):
    try:
        response = requests.get(
            ORS_GEOCODE_URL,
            params={"text": query, "size": 1},
            headers={"Authorization": api_key},
            timeout=20,
        )
    except requests.RequestException as exc:
        raise RoutingError(f"Geocoding failed: {exc}", status=502) from exc
    if response.status_code != 200:
        raise RoutingError(_error_message(response, "Geocoding failed"), status=502)
    features = response.json().get("features") or []
    if not features:
        raise RoutingError(f"No location found for '{query}'.")
    feature = features[0]
    lon, lat = feature["geometry"]["coordinates"]
    label = feature.get("properties", {}).get("label") or query
    return {"label": label, "lat": float(lat), "lon": float(lon)}


def _geocode_keyless(query):
    result = _geocode_nominatim(query)
    if result:
        return result
    result = _geocode_open_meteo(query)
    if result:
        return result
    raise RoutingError(f"No location found for '{query}'.")


def _geocode_nominatim(query):
    try:
        response = requests.get(
            NOMINATIM_URL,
            params={"q": query, "format": "jsonv2", "limit": 1},
            headers={"User-Agent": USER_AGENT},
            timeout=15,
        )
    except requests.RequestException:
        return None
    if response.status_code != 200:
        return None
    try:
        items = response.json()
    except ValueError:
        return None
    if not items:
        return None
    item = items[0]
    return {
        "label": item.get("display_name") or query,
        "lat": float(item["lat"]),
        "lon": float(item["lon"]),
    }


def _geocode_open_meteo(query):
    try:
        response = requests.get(
            OPEN_METEO_GEO_URL,
            params={"name": query, "count": 1, "format": "json"},
            timeout=15,
        )
    except requests.RequestException:
        return None
    if response.status_code != 200:
        return None
    try:
        results = response.json().get("results") or []
    except ValueError:
        return None
    if not results:
        return None
    item = results[0]
    parts = [item.get("name"), item.get("admin1"), item.get("country_code")]
    label = ", ".join(part for part in parts if part) or query
    return {
        "label": label,
        "lat": float(item["latitude"]),
        "lon": float(item["longitude"]),
    }


def _error_message(response, fallback):
    try:
        body = response.json()
    except ValueError:
        return f"{fallback} ({response.status_code})."
    error = body.get("error")
    if isinstance(error, dict) and error.get("message"):
        return error["message"]
    if isinstance(error, str):
        return error
    return f"{fallback} ({response.status_code})."
