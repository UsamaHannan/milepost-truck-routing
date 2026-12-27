import { useEffect, useMemo, useRef } from "react";
import {
  CircleMarker,
  MapContainer,
  Polyline,
  Popup,
  TileLayer,
  Tooltip,
  ZoomControl,
  useMap,
} from "react-leaflet";
import L from "leaflet";
import { RISK_COLOR, RISK_MILES, ROUTE_COLORS, SCORE_RGBA, formatWhen, routeName } from "../risk";

export default function MapView({
  plan,
  selectedId,
  hour,
  showHeatmap,
  showCheckpoints,
  onSelect,
}) {
  const orderedRoutes = useMemo(() => {
    const routes = plan?.routes || [];
    const others = routes.filter((route) => route.id !== selectedId);
    const active = routes.filter((route) => route.id === selectedId);
    return [...others, ...active];
  }, [plan, selectedId]);

  const selectedRoute = orderedRoutes.find((route) => route.id === selectedId) || orderedRoutes[orderedRoutes.length - 1];
  const destinationEta = selectedRoute?.checkpoints?.[selectedRoute.checkpoints.length - 1]?.eta;

  return (
    <MapContainer
      center={[39.8, -98.6]}
      zoom={4}
      className="map"
      zoomControl={false}
      preferCanvas
    >
      <ZoomControl position="topright" />
      <TileLayer
        attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'
        url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
      />
      {plan && <FitRoutes plan={plan} />}
      {plan && showHeatmap && <CorridorHeat points={plan.heatmap.points} hour={hour} />}
      {orderedRoutes.map((route) => {
        const isSelected = route.id === selectedId;
        const arrivalEta = route.checkpoints?.[route.checkpoints.length - 1]?.eta;
        return (
          <Polyline
            key={route.id}
            positions={route.geometry}
            pathOptions={{
              color: ROUTE_COLORS[route.id],
              weight: isSelected ? 7 : 3.5,
              opacity: isSelected ? 0.95 : 0.6,
            }}
            eventHandlers={{ click: () => onSelect(route.id) }}
          >
            <Tooltip sticky direction="top" className="map-tooltip">
              <strong>
                {routeName(route.id)} (#{route.rank})
                {route.recommended ? " · Recommended" : ""}
              </strong>
              <div>
                {route.duration_label} · {route.distance_miles.toFixed(0)} mi · Avg{" "}
                {route.average_risk.toFixed(2)}
              </div>
            </Tooltip>
            <Popup>
              <div className="popup">
                <div className="popup-head">
                  <strong>
                    {routeName(route.id)} · #{route.rank}
                  </strong>
                  {route.recommended && <span className="popup-badge">Recommended</span>}
                </div>
                <p>
                  {route.duration_label} · {route.distance_miles.toFixed(1)} mi · Avg risk{" "}
                  {route.average_risk.toFixed(2)}
                </p>
                {arrivalEta && <p>Arrival ETA: {formatWhen(arrivalEta)}</p>}
                <div className="popup-miles">
                  {RISK_MILES.map(([key, label, level]) => (
                    <span key={key}>
                      <i style={{ background: RISK_COLOR[level] }} />
                      {label}: {route[key].toFixed(0)} mi
                    </span>
                  ))}
                </div>
                {route.recommended && <p className="popup-reason">Chosen for {route.reason}.</p>}
              </div>
            </Popup>
          </Polyline>
        );
      })}
      {showCheckpoints &&
        orderedRoutes.flatMap((route) => {
          const isSelected = route.id === selectedId;
          return route.checkpoints.map((point) => (
            <CircleMarker
              key={`${route.id}-${point.mile}`}
              center={[point.lat, point.lon]}
              radius={isSelected ? 6.5 : 4}
              pathOptions={{
                color: "#121418",
                weight: isSelected ? 1.5 : 1,
                fillColor: RISK_COLOR[point.risk],
                fillOpacity: isSelected ? 1 : 0.72,
              }}
              eventHandlers={{ click: () => onSelect(route.id) }}
            >
              <Popup>
                <div className="popup">
                  <div className="popup-head">
                    <strong>
                      {routeName(route.id)} · mile {point.mile.toFixed(0)}
                    </strong>
                    <span
                      className="popup-risk"
                      style={{ background: RISK_COLOR[point.risk] }}
                    >
                      {point.risk_label}
                    </span>
                  </div>
                  <p>ETA: {formatWhen(point.eta)}</p>
                  <p>
                    Wind {point.weather.wind_mph} mph · Rain {point.weather.rain_in_hr} in/hr · Snow{" "}
                    {point.weather.snow_in_hr} in/hr
                  </p>
                  <p>
                    Set by {point.driver}
                    {point.load_note ? ` — ${point.load_note}` : ""}
                  </p>
                </div>
              </Popup>
            </CircleMarker>
          ));
        })}
      {plan?.origin && (
        <CircleMarker
          center={[plan.origin.lat, plan.origin.lon]}
          radius={9}
          pathOptions={{ color: "#ffffff", weight: 2.5, fillColor: "#2563eb", fillOpacity: 1 }}
        >
          <Tooltip direction="top" offset={[0, -8]} className="map-tooltip">
            <strong>Origin</strong>
            <div>{plan.origin.label}</div>
          </Tooltip>
          <Popup>
            <div className="popup">
              <strong>Origin</strong>
              <p>{plan.origin.label}</p>
              <p>Departure: {formatWhen(plan.departure)}</p>
            </div>
          </Popup>
        </CircleMarker>
      )}
      {plan?.destination && (
        <CircleMarker
          center={[plan.destination.lat, plan.destination.lon]}
          radius={9}
          pathOptions={{ color: "#ffffff", weight: 2.5, fillColor: "#e3b341", fillOpacity: 1 }}
        >
          <Tooltip direction="top" offset={[0, -8]} className="map-tooltip">
            <strong>Destination</strong>
            <div>{plan.destination.label}</div>
          </Tooltip>
          <Popup>
            <div className="popup">
              <strong>Destination</strong>
              <p>{plan.destination.label}</p>
              {destinationEta && selectedRoute && (
                <p>
                  {routeName(selectedRoute.id)} ETA: {formatWhen(destinationEta)}
                </p>
              )}
            </div>
          </Popup>
        </CircleMarker>
      )}
    </MapContainer>
  );
}

function FitRoutes({ plan }) {
  const map = useMap();
  useEffect(() => {
    const latlngs = (plan?.routes || []).flatMap((route) => route.geometry);
    if (latlngs.length) {
      map.fitBounds(latlngs, { padding: [44, 44] });
    }
  }, [map, plan]);
  return null;
}

function CorridorHeat({ points, hour }) {
  const map = useMap();
  const layerRef = useRef(null);

  useEffect(() => {
    if (!points?.length) return undefined;
    const layer = new CorridorCanvas(points, hour);
    layerRef.current = layer;
    layer.addTo(map);
    return () => {
      map.removeLayer(layer);
      layerRef.current = null;
    };
  }, [map, points]);

  useEffect(() => {
    if (layerRef.current) {
      layerRef.current.setHour(hour);
    }
  }, [hour]);

  return null;
}

const STAMP_SIZE = 128;

function createRiskStamps() {
  const stamps = {};
  const half = STAMP_SIZE / 2;
  for (let score = 1; score <= 5; score += 1) {
    const offscreen = document.createElement("canvas");
    offscreen.width = STAMP_SIZE;
    offscreen.height = STAMP_SIZE;
    const ctx = offscreen.getContext("2d");
    const gradient = ctx.createRadialGradient(half, half, 0, half, half, half);
    gradient.addColorStop(0, SCORE_RGBA[score] || SCORE_RGBA[1]);
    gradient.addColorStop(1, "rgba(0,0,0,0)");
    ctx.fillStyle = gradient;
    ctx.fillRect(0, 0, STAMP_SIZE, STAMP_SIZE);
    stamps[score] = offscreen;
  }
  return stamps;
}

const CorridorCanvas = L.Layer.extend({
  initialize(points, hour) {
    this._points = points;
    this._hour = hour;
    this._stamps = createRiskStamps();
    this._frameId = null;
    this._lastSize = { x: 0, y: 0, ratio: 0 };
  },
  setHour(hour) {
    if (this._hour === hour) return;
    this._hour = hour;
    this._scheduleRender();
  },
  onAdd(map) {
    this._map = map;
    // Own pane below the overlay pane (400) so the heatmap never covers the
    // route lines when the layer is re-added on a later search.
    const pane = map.getPane("corridor") || map.createPane("corridor");
    pane.style.zIndex = 350;
    this._canvas = L.DomUtil.create("canvas", "corridor-canvas");
    pane.appendChild(this._canvas);
    this._draw = () => this._scheduleRender();
    map.on("move zoom viewreset resize", this._draw, this);
    this._render();
  },
  onRemove(map) {
    if (this._frameId !== null) {
      cancelAnimationFrame(this._frameId);
      this._frameId = null;
    }
    map.off("move zoom viewreset resize", this._draw, this);
    this._canvas.remove();
  },
  _scheduleRender() {
    if (this._frameId !== null) return;
    this._frameId = requestAnimationFrame(() => {
      this._frameId = null;
      this._render();
    });
  },
  _render() {
    const map = this._map;
    if (!map || !this._canvas) return;
    const size = map.getSize();
    const canvas = this._canvas;
    const ratio = window.devicePixelRatio || 1;
    if (
      this._lastSize.x !== size.x ||
      this._lastSize.y !== size.y ||
      this._lastSize.ratio !== ratio
    ) {
      canvas.width = size.x * ratio;
      canvas.height = size.y * ratio;
      canvas.style.width = `${size.x}px`;
      canvas.style.height = `${size.y}px`;
      this._lastSize = { x: size.x, y: size.y, ratio };
    }
    L.DomUtil.setPosition(canvas, map.containerPointToLayerPoint([0, 0]));
    const ctx = canvas.getContext("2d");
    ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
    ctx.clearRect(0, 0, size.x, size.y);
    const radius = Math.max(22, Math.min(78, 14 * 2 ** (map.getZoom() - 6)));
    const diameter = radius * 2;
    const hour = this._hour;
    for (const point of this._points) {
      const xy = map.latLngToContainerPoint([point.lat, point.lon]);
      if (xy.x < -radius || xy.y < -radius || xy.x > size.x + radius || xy.y > size.y + radius) {
        continue;
      }
      const score = point.risk[hour] || 1;
      const stamp = this._stamps[score] || this._stamps[1];
      ctx.drawImage(stamp, xy.x - radius, xy.y - radius, diameter, diameter);
    }
  },
});
