import { RISK_COLOR, RISK_MILES, ROUTE_COLORS, formatWhen, routeName } from "../risk";

export default function RoutePanel({ plan, selectedId, onSelect }) {
  if (!plan) {
    return (
      <section className="route-panel empty">
        <h2>Three routes, one recommendation</h2>
        <p>
          Enter a trip. The app samples weather at the truck’s estimated arrival on each
          checkpoint, then ranks routes by No Travel miles, severe miles, high miles, average
          risk, and travel time.
        </p>
      </section>
    );
  }

  return (
    <section className="route-panel">
      <h2>Routes</h2>
      <ol>
        {plan.routes.map((route) => {
          const total = RISK_MILES.reduce((sum, [key]) => sum + route[key], 0) || 1;
          const selected = route.id === selectedId;
          const arrivalEta = route.checkpoints?.[route.checkpoints.length - 1]?.eta;
          return (
            <li key={route.id}>
              <button
                type="button"
                className={selected ? "route-card selected" : "route-card"}
                onClick={() => onSelect(route.id)}
              >
                <header>
                  <span className="swatch" style={{ background: ROUTE_COLORS[route.id] }} />
                  <strong>
                    {routeName(route.id)}
                    <em>#{route.rank}</em>
                  </strong>
                  {route.recommended && <span className="badge">Recommended</span>}
                </header>
                <p className="stats">
                  <span>{route.duration_label}</span>
                  <span>{route.distance_miles.toFixed(0)} mi</span>
                  <span>Avg {route.average_risk.toFixed(2)}</span>
                </p>
                {arrivalEta && (
                  <p className="eta-line">ETA {formatWhen(arrivalEta)}</p>
                )}
                <div className="bar" aria-hidden="true">
                  {RISK_MILES.map(([key, , level]) => (
                    <i
                      key={key}
                      style={{
                        width: `${(route[key] / total) * 100}%`,
                        background: RISK_COLOR[level],
                      }}
                    />
                  ))}
                </div>
                <dl className="mile-grid">
                  {[...RISK_MILES].reverse().map(([key, label, level]) => (
                    <div key={key}>
                      <dt>
                        <i className="dot" style={{ background: RISK_COLOR[level] }} />
                        {label}
                      </dt>
                      <dd>{route[key].toFixed(0)} mi</dd>
                    </div>
                  ))}
                </dl>
                {route.recommended && <p className="reason">Chosen for {route.reason}.</p>}
              </button>
            </li>
          );
        })}
      </ol>
    </section>
  );
}
