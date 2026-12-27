import { useState } from "react";

function nextHourValue() {
  const now = new Date();
  now.setMinutes(0, 0, 0);
  now.setHours(now.getHours() + 1);
  const pad = (value) => String(value).padStart(2, "0");
  return `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())}T${pad(now.getHours())}:00`;
}

export default function TripForm({ onSubmit, loading }) {
  const [origin, setOrigin] = useState("");
  const [destination, setDestination] = useState("");
  const [departure, setDeparture] = useState(nextHourValue);
  const [load, setLoad] = useState("28000");
  const [sampleMiles, setSampleMiles] = useState("10");

  function handleSubmit(event) {
    event.preventDefault();
    const when = new Date(departure);
    if (Number.isNaN(when.getTime())) {
      onSubmit(null, "Enter a departure date and time.");
      return;
    }
    onSubmit({
      origin: origin.trim(),
      destination: destination.trim(),
      departure: when.toISOString(),
      load_weight_lb: Number(load),
      sample_miles: Number(sampleMiles),
    });
  }

  return (
    <form className="trip-form" onSubmit={handleSubmit}>
      <label>
        Origin
        <input
          value={origin}
          onChange={(event) => setOrigin(event.target.value)}
          placeholder="Chicago, IL"
          required
        />
      </label>
      <label>
        Destination
        <input
          value={destination}
          onChange={(event) => setDestination(event.target.value)}
          placeholder="Detroit, MI"
          required
        />
      </label>
      <label>
        Departure
        <input
          type="datetime-local"
          value={departure}
          onChange={(event) => setDeparture(event.target.value)}
          required
        />
      </label>
      <div className="split">
        <label>
          Load weight (lb)
          <input
            type="number"
            min="0"
            max="200000"
            step="100"
            value={load}
            onChange={(event) => setLoad(event.target.value)}
            required
          />
        </label>
        <label>
          Sample every
          <select value={sampleMiles} onChange={(event) => setSampleMiles(event.target.value)}>
            <option value="10">10 miles</option>
            <option value="25">25 miles</option>
            <option value="50">50 miles</option>
          </select>
        </label>
      </div>
      <button type="submit" disabled={loading}>
        {loading ? "Scoring routes…" : "Compare routes"}
      </button>
    </form>
  );
}
