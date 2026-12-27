import { useEffect, useState } from "react";
import { formatWhen, hourStamp } from "../risk";

export default function ForecastSlider({ anchor, hour, onChange }) {
  const [playing, setPlaying] = useState(false);
  const stamp = anchor ? hourStamp(anchor, hour) : null;

  useEffect(() => {
    setPlaying(false);
  }, [anchor]);

  useEffect(() => {
    if (!playing || !anchor) return undefined;
    if (hour >= 48) {
      setPlaying(false);
      return undefined;
    }
    const timer = window.setTimeout(() => {
      onChange(hour + 1);
    }, 350);
    return () => window.clearTimeout(timer);
  }, [playing, anchor, hour, onChange]);

  function handleToggle() {
    if (!anchor) return;
    if (!playing && hour >= 48) {
      onChange(0);
    }
    setPlaying((current) => !current);
  }

  return (
    <div className="slider-card">
      <div className="slider-copy">
        <div>
          <span>Forecast hour {hour}</span>
          <strong>{stamp ? formatWhen(stamp.toISOString()) : "0–48 h"}</strong>
        </div>
        <button
          type="button"
          className="play-btn"
          onClick={handleToggle}
          disabled={!anchor}
          aria-label={playing ? "Pause forecast playback" : "Play 48-hour forecast"}
        >
          {playing ? "Pause" : "Play"}
        </button>
      </div>
      <input
        type="range"
        min="0"
        max="48"
        step="1"
        value={hour}
        aria-label="Forecast hour from now"
        onChange={(event) => {
          setPlaying(false);
          onChange(Number(event.target.value));
        }}
      />
      <p>Drag to move the corridor heatmap. Hours are already loaded, so the map does not ask again.</p>
    </div>
  );
}
