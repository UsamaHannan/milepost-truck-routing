# Milepost — weather-aware truck routing

React + Django app that scores three truck routes by weather risk and travel time. A driver enters an origin, a destination, a departure, and a load weight. The API returns three routes, checkpoints sampled along each route, a recommendation, and a 0–48 hour corridor heatmap.

## What you need

- Python 3.12
- Node.js 18+
- Optional: a free [OpenRouteService](https://openrouteservice.org/) API key. Without a key, the backend automatically uses keyless Nominatim/Open-Meteo geocoding and Valhalla `truck` routing (with load weight in metric tonnes, falling back to OSRM only if Valhalla is unavailable) so the app works immediately out of the box.

Weather comes from [Open-Meteo](https://open-meteo.com/) and does not need a key. Maps use OpenStreetMap tiles through Leaflet.

## Run locally

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env
```

Optional: put your key in `backend/.env` if you want OpenRouteService HGV routing:

```
ORS_API_KEY=your-key
```

```powershell
python manage.py test routing.tests
python manage.py runserver
```

In a second terminal:

```powershell
cd frontend
npm install
npm run dev
```

Open http://localhost:5173. The Vite dev server proxies `/api` to Django on port 8000.

## Request

`POST /api/plan`

```json
{
  "origin": "Chicago, IL",
  "destination": "Detroit, MI",
  "departure": "2026-12-28T14:00:00Z",
  "load_weight_lb": 28000,
  "sample_miles": 10
}
```

`sample_miles` is `10`, `25`, or `50`. Departure must fall inside the hourly forecast, roughly the next 7 days.

## How a route is scored

1. Geocode both places and request three truck routes from OpenRouteService (`driving-hgv`, when `ORS_API_KEY` is set) or keyless Valhalla (`costing: "truck"` with load weight in metric tonnes, falling back to OSRM only if Valhalla is unavailable). If the provider returns fewer than three distinct paths, the API inserts a side waypoint and asks again. If the network still cannot produce three, the response says so.
2. Checkpoints are placed every 10, 25, or 50 miles. Arrival time at each point is departure plus the router’s cumulative drive time to that mile, not a single average speed.
3. Wind, rain, and snow at that arrival hour are converted to mph and inches per hour, then banded:

| Condition | Low | Moderate | High | Severe | No Travel |
| --- | --- | --- | --- | --- | --- |
| Wind | <25 mph | 25–34 | 35–44 | 45–54 | ≥55 mph |
| Rain | <0.10 in/hr | 0.10–0.25 | 0.25–0.50 | 0.50–1.00 | >1.00 |
| Snow | <0.5 in/hr | 0.5–1.0 | 1.0–2.0 | 2.0–3.0 | >3.0 |

The checkpoint level is the worst of the three. Load weight can only raise the wind band:

- Wind ≥ 55 mph is No Travel for any load.
- Wind 45–54 mph and load over 30,000 lb becomes No Travel.
- Wind 35–44 mph and load over 40,000 lb becomes Severe.

Miles between checkpoints inherit the worse of the two ends. Routes are ordered by fewest No Travel miles, then fewest severe miles, then fewest high miles, then lowest average risk (Low = 1 … No Travel = 5), then shortest travel time. No Travel is ordered first so a blocked route cannot beat a merely severe route by having zero severe miles.

## Map

All three polylines stay on the map. Checkpoints are colored by risk and show ETA plus the condition that set the level. The corridor heatmap is a grid along the routes, prefetched for hours 0 through 48. The slider only swaps that grid in the browser.

## Tests

```powershell
cd backend
python manage.py test routing.tests
```

Covers band edges, both load exceptions, sampling ETAs, unit conversion, recommendation order, and request validation.

## Hosting

Backend (`render.yaml` is set for Render):

- Root directory `backend`
- Build: `pip install -r requirements.txt`
- Start: `gunicorn config.wsgi:application --bind 0.0.0.0:$PORT`
- Env: `ORS_API_KEY`, `DEBUG=false`, `DJANGO_SECRET_KEY`, `ALLOWED_HOSTS`, and `CORS_ALLOWED_ORIGINS` set to the frontend origin

Frontend (Vercel or Netlify, root `frontend`):

- Build command `npm run build`, output `dist`
- Env: `VITE_API_BASE` = the hosted API origin, with no trailing slash

Health check: `GET /api/health`.

## Loom walkthrough (5–10 minutes)

Record against the hosted URL, then replace the line below.

Walkthrough: _add the Loom URL here_

Cover these beats and stay under 10 minutes:

1. Enter a real trip, a departure, and a load under 30,000 lb. Show three routes and which one was recommended.
2. Raise the load above 30,000 lb, then above 40,000 lb, and show a checkpoint move to No Travel or Severe when the wind band allows it.
3. Open one checkpoint and show its ETA is later than departure by the drive time to that mile.
4. Drag the 0–48 hour slider and show the corridor change without a new route request.
5. Say the sort order in one sentence: No Travel miles, severe miles, high miles, average risk, then travel time.
