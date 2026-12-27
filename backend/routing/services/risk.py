"""Weather bands, load upgrades, mile totals, and route ranking."""

LEVELS = ("low", "moderate", "high", "severe", "no_travel")
SCORES = {"low": 1, "moderate": 2, "high": 3, "severe": 4, "no_travel": 5}
LABELS = {
    "low": "Low",
    "moderate": "Moderate",
    "high": "High",
    "severe": "Severe",
    "no_travel": "No Travel",
}
_PRIORITY = {"wind": 3, "snow": 2, "rain": 1}

# No Travel miles are ordered before the four published keys. A route that is
# No Travel for part of the trip has zero Severe miles, so the published order
# alone would rank it ahead of a route that is merely Severe. Putting No Travel
# miles first keeps any No Travel route behind routes that are only Severe or better.
_LADDER = (
    ("no_travel_miles", "fewest No Travel miles"),
    ("severe_miles", "fewest severe miles"),
    ("high_miles", "fewest high miles"),
    ("average_risk", "lowest average risk"),
    ("duration_seconds", "shortest travel time"),
)


def band_wind(mph):
    mph = float(mph)
    if mph >= 55:
        return "no_travel"
    if mph >= 45:
        return "severe"
    if mph >= 35:
        return "high"
    if mph >= 25:
        return "moderate"
    return "low"


def band_rain(inches_per_hour):
    value = float(inches_per_hour)
    if value > 1.00:
        return "no_travel"
    if value >= 0.50:
        return "severe"
    if value >= 0.25:
        return "high"
    if value >= 0.10:
        return "moderate"
    return "low"


def band_snow(inches_per_hour):
    value = float(inches_per_hour)
    if value > 3.0:
        return "no_travel"
    if value >= 2.0:
        return "severe"
    if value >= 1.0:
        return "high"
    if value >= 0.5:
        return "moderate"
    return "low"


def apply_load(wind_mph, load_lb):
    """Return the wind band after the load rules. Load can only raise the band."""
    wind_mph = float(wind_mph)
    load_lb = float(load_lb)
    base = band_wind(wind_mph)
    if wind_mph >= 55:
        return "no_travel", "wind at or above 55 mph is No Travel for any load"
    if 45 <= wind_mph < 55 and load_lb > 30000:
        return "no_travel", "wind 45–54 mph with load over 30,000 lb"
    if 35 <= wind_mph < 45 and load_lb > 40000:
        return "severe", "wind 35–44 mph with load over 40,000 lb"
    return base, None


def worse(left, right):
    return left if SCORES[left] >= SCORES[right] else right


def classify_checkpoint(wind_mph, rain_in_hr, snow_in_hr, load_lb):
    wind_band, load_note = apply_load(wind_mph, load_lb)
    rain_band = band_rain(rain_in_hr)
    snow_band = band_snow(snow_in_hr)
    bands = {"wind": wind_band, "rain": rain_band, "snow": snow_band}
    driver, level = max(
        bands.items(),
        key=lambda item: (SCORES[item[1]], _PRIORITY[item[0]]),
    )
    return {
        "risk": level,
        "risk_score": SCORES[level],
        "risk_label": LABELS[level],
        "driver": driver,
        "load_note": load_note,
        "bands": {
            "wind": band_wind(wind_mph),
            "wind_after_load": wind_band,
            "rain": rain_band,
            "snow": snow_band,
        },
        "weather": {
            "wind_mph": round(float(wind_mph), 1),
            "rain_in_hr": round(float(rain_in_hr), 3),
            "snow_in_hr": round(float(snow_in_hr), 3),
        },
    }


def summarize_checkpoints(checkpoints):
    totals = {level: 0.0 for level in LEVELS}
    for index in range(len(checkpoints) - 1):
        start = checkpoints[index]
        end = checkpoints[index + 1]
        miles = max(0.0, end["mile"] - start["mile"])
        totals[worse(start["risk"], end["risk"])] += miles
    scores = [point["risk_score"] for point in checkpoints] or [1]
    return {
        "low_miles": totals["low"],
        "moderate_miles": totals["moderate"],
        "high_miles": totals["high"],
        "severe_miles": totals["severe"],
        "no_travel_miles": totals["no_travel"],
        "average_risk": sum(scores) / len(scores),
    }


def _reason(winner, rest):
    if not rest:
        return "only available route"
    contenders = list(rest)
    for field, label in _LADDER:
        winner_value = winner[field]
        if all(winner_value < other[field] - 1e-9 for other in contenders):
            return label
        contenders = [
            other for other in contenders if abs(other[field] - winner_value) <= 1e-9
        ]
        if not contenders:
            return label
    return "tied on every rule; first route kept"


def rank_routes(routes):
    """Sort in place-independent order and mark the recommendation."""
    ordered = sorted(
        routes,
        key=lambda route: (
            route["no_travel_miles"],
            route["severe_miles"],
            route["high_miles"],
            route["average_risk"],
            route["duration_seconds"],
        ),
    )
    winner = ordered[0]
    reason = _reason(winner, ordered[1:])
    ranked = []
    for index, route in enumerate(ordered, start=1):
        ranked.append(
            {
                **route,
                "rank": index,
                "recommended": index == 1,
                "reason": reason if index == 1 else None,
            }
        )
    return ranked, {"route_id": winner["id"], "reason": reason}
