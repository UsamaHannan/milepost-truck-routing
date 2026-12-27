export const ROUTE_COLORS = {
  "route-a": "#8eb7ff",
  "route-b": "#e3b341",
  "route-c": "#73d6b0",
};

export const RISK_COLOR = {
  low: "#8fd6a8",
  moderate: "#e3b341",
  high: "#ef8a3a",
  severe: "#ef5b4a",
  no_travel: "#b4233c",
};

export const SCORE_COLOR = {
  1: "#8fd6a8",
  2: "#e3b341",
  3: "#ef8a3a",
  4: "#ef5b4a",
  5: "#d1234a",
};

export const SCORE_RGBA = {
  1: "rgba(143, 214, 168, 0.45)",
  2: "rgba(227, 179, 65, 0.50)",
  3: "rgba(239, 138, 58, 0.55)",
  4: "rgba(239, 91, 74, 0.62)",
  5: "rgba(209, 35, 74, 0.72)",
};

export const RISK_MILES = [
  ["low_miles", "Low", "low"],
  ["moderate_miles", "Moderate", "moderate"],
  ["high_miles", "High", "high"],
  ["severe_miles", "Severe", "severe"],
  ["no_travel_miles", "No Travel", "no_travel"],
];

export function routeName(id) {
  return { "route-a": "Route A", "route-b": "Route B", "route-c": "Route C" }[id] || id;
}

export function formatWhen(iso) {
  if (!iso) return "";
  return new Date(iso).toLocaleString([], {
    weekday: "short",
    month: "short",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
  });
}

export function hourStamp(anchor, hour) {
  return new Date(new Date(anchor).getTime() + hour * 3600 * 1000);
}
