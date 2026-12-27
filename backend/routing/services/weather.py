"""Hourly forecast fetch plus unit conversion to mph and inches per hour."""

from datetime import datetime, timedelta, timezone

import requests

from routing.services.errors import RoutingError

FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
_TOLERANCE_SECONDS = 90 * 60


def wind_to_mph(value, unit):
    if value is None:
        return 0.0
    label = (unit or "mph").lower().replace(" ", "")
    speed = float(value)
    if label in {"mph", "mp/h"}:
        return speed
    if label in {"km/h", "kmh"}:
        return speed * 0.621371
    if label in {"m/s", "ms"}:
        return speed * 2.236936
    if label in {"kn", "kt"}:
        return speed * 1.15078
    raise RoutingError(f"Unsupported wind unit '{unit}'.", status=502)


def precip_to_inches(value, unit):
    if value is None:
        return 0.0
    label = (unit or "inch").lower().replace(" ", "")
    amount = float(value)
    if label in {"inch", "in"}:
        return amount
    if label == "mm":
        return amount / 25.4
    if label == "cm":
        return amount / 2.54
    raise RoutingError(f"Unsupported precipitation unit '{unit}'.", status=502)


class HourlySeries:
    def __init__(self, times, wind_mph, rain_in_hr, snow_in_hr):
        self.times = times
        self.wind_mph = wind_mph
        self.rain_in_hr = rain_in_hr
        self.snow_in_hr = snow_in_hr

    def nearest(self, moment):
        if not self.times:
            raise RoutingError("Weather forecast was empty.", status=502)
        target = _as_utc(moment)
        best_index = 0
        best_delta = None
        for index, stamp in enumerate(self.times):
            delta = abs((stamp - target).total_seconds())
            if best_delta is None or delta < best_delta:
                best_index = index
                best_delta = delta
        if best_delta is None or best_delta > _TOLERANCE_SECONDS:
            last = self.times[-1].isoformat()
            raise RoutingError(
                "That departure is outside the hourly forecast window "
                f"(available through {last}).",
                status=422,
            )
        return best_index, {
            "wind_mph": self.wind_mph[best_index],
            "rain_in_hr": self.rain_in_hr[best_index],
            "snow_in_hr": self.snow_in_hr[best_index],
            "time": self.times[best_index],
        }


def fetch_forecast(points, start, end):
    """Return {(lat, lon) rounded: HourlySeries} for each unique cell."""
    cells = []
    seen = set()
    for lat, lon in points:
        key = (round(float(lat), 2), round(float(lon), 2))
        if key not in seen:
            seen.add(key)
            cells.append(key)
    if not cells:
        raise RoutingError("No weather points to sample.", status=422)

    series = {}
    for chunk in _chunks(cells, 80):
        payload = _request_chunk(chunk, start, end)
        items = payload if isinstance(payload, list) else [payload]
        if len(items) != len(chunk):
            raise RoutingError(
                "Weather service returned an unexpected number of locations.",
                status=502,
            )
        for key, item in zip(chunk, items):
            series[key] = _series_from_item(item)
    return series


def _request_chunk(cells, start, end):
    params = {
        "latitude": ",".join(f"{lat:.2f}" for lat, _lon in cells),
        "longitude": ",".join(f"{lon:.2f}" for _lat, lon in cells),
        "hourly": "wind_speed_10m,rain,snowfall",
        "wind_speed_unit": "mph",
        "precipitation_unit": "inch",
        "timezone": "UTC",
        "start_date": _as_utc(start).date().isoformat(),
        "end_date": _as_utc(end).date().isoformat(),
    }
    try:
        response = requests.get(FORECAST_URL, params=params, timeout=40)
    except requests.RequestException as exc:
        raise RoutingError(f"Weather request failed: {exc}", status=502) from exc
    if response.status_code != 200:
        reason = "Weather request failed."
        try:
            reason = response.json().get("reason") or reason
        except ValueError:
            reason = f"{reason} ({response.status_code})"
        raise RoutingError(reason, status=502)
    return response.json()


def _series_from_item(item):
    hourly = item.get("hourly") or {}
    units = item.get("hourly_units") or {}
    times = [_parse_time(value) for value in hourly.get("time") or []]
    if not times:
        raise RoutingError("Weather forecast did not include hourly times.", status=502)
    wind = [
        wind_to_mph(value, units.get("wind_speed_10m", "mp/h"))
        for value in hourly.get("wind_speed_10m") or []
    ]
    rain = [
        precip_to_inches(value, units.get("rain", "inch"))
        for value in hourly.get("rain") or []
    ]
    snow = [
        precip_to_inches(value, units.get("snowfall", "inch"))
        for value in hourly.get("snowfall") or []
    ]
    width = len(times)
    if not (len(wind) == len(rain) == len(snow) == width):
        raise RoutingError("Weather forecast arrays did not line up.", status=502)
    return HourlySeries(times, wind, rain, snow)


def forecast_window(now, departure, extra_hours=72):
    start = min(now, departure) - timedelta(hours=2)
    end = max(now + timedelta(hours=50), departure + timedelta(hours=extra_hours))
    if end - start > timedelta(days=12):
        end = start + timedelta(days=12)
    return start, end


def _chunks(items, size):
    for index in range(0, len(items), size):
        yield items[index : index + size]


def _parse_time(value):
    stamp = datetime.fromisoformat(value)
    if stamp.tzinfo is None:
        stamp = stamp.replace(tzinfo=timezone.utc)
    return stamp.astimezone(timezone.utc)


def _as_utc(moment):
    if moment.tzinfo is None:
        return moment.replace(tzinfo=timezone.utc)
    return moment.astimezone(timezone.utc)
