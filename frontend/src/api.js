const API_BASE = (import.meta.env.VITE_API_BASE || "").replace(/\/+$/, "");

export async function planTrip(body) {
  let response;
  try {
    response = await fetch(`${API_BASE}/api/plan`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
  } catch {
    throw new Error("Could not reach the routing API. Start the Django server and try again.");
  }
  const payload = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error(payload.error || "The route could not be scored.");
  }
  return payload;
}
