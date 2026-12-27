import { useState } from "react";
import { planTrip } from "./api";
import ForecastSlider from "./components/ForecastSlider";
import MapView from "./components/MapView";
import RoutePanel from "./components/RoutePanel";
import TripForm from "./components/TripForm";
import { RISK_COLOR } from "./risk";

export default function App() {
  const [plan, setPlan] = useState(null);
  const [selectedId, setSelectedId] = useState(null);
  const [hour, setHour] = useState(0);
  const [showHeatmap, setShowHeatmap] = useState(true);
  const [showCheckpoints, setShowCheckpoints] = useState(true);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  async function handleSubmit(body, formError) {
    if (!body) {
      setError(formError || "Check the trip details.");
      return;
    }
    setLoading(true);
    setError("");
    try {
      const next = await planTrip(body);
      const winner = next.routes.find((route) => route.recommended) || next.routes[0];
      setPlan(next);
      setSelectedId(winner?.id || null);
      setHour(0);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="app">
      <aside>
        <header className="brand">
          <p className="eyebrow">Milepost</p>
          <h1>Weather-aware truck routing</h1>
        </header>
        <TripForm onSubmit={handleSubmit} loading={loading} />
        {error && <p className="error">{error}</p>}
        <RoutePanel plan={plan} selectedId={selectedId} onSelect={setSelectedId} />
        <ForecastSlider anchor={plan?.heatmap.anchor} hour={hour} onChange={setHour} />
        <ul className="legend">
          {Object.entries(RISK_COLOR).map(([level, color]) => (
            <li key={level}>
              <i style={{ background: color }} />
              {level.replace("_", " ")}
            </li>
          ))}
        </ul>
      </aside>
      <main className="map-wrap">
        {plan && (
          <div className="map-controls" role="group" aria-label="Map layers">
            <button
              type="button"
              className={showHeatmap ? "chip active" : "chip"}
              aria-pressed={showHeatmap}
              onClick={() => setShowHeatmap((value) => !value)}
            >
              Heatmap
            </button>
            <button
              type="button"
              className={showCheckpoints ? "chip active" : "chip"}
              aria-pressed={showCheckpoints}
              onClick={() => setShowCheckpoints((value) => !value)}
            >
              Checkpoints
            </button>
          </div>
        )}
        <MapView
          plan={plan}
          selectedId={selectedId}
          hour={hour}
          showHeatmap={showHeatmap}
          showCheckpoints={showCheckpoints}
          onSelect={setSelectedId}
        />
      </main>
    </div>
  );
}
