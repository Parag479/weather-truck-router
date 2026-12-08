const API_BASE = (import.meta.env.VITE_API_BASE_URL || "").replace(/\/$/, "");

async function parseJsonOrThrow(response) {
  let data = null;
  try {
    data = await response.json();
  } catch {
    data = null;
  }
  if (!response.ok) {
    const message =
      (data && (data.error || data.detail)) ||
      `Request failed with status ${response.status}`;
    throw new Error(message);
  }
  return data;
}

export async function geocodePlaces(query, signal) {
  const url = `${API_BASE}/api/geocode/?q=${encodeURIComponent(query)}`;
  const response = await fetch(url, { signal });
  const data = await parseJsonOrThrow(response);
  return data.results || [];
}

export async function analyzeRoutes(payload, signal) {
  const url = `${API_BASE}/api/routes/`;
  const response = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
    signal,
  });
  return parseJsonOrThrow(response);
}
