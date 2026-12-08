export const RISK_LEVELS = [
  "Low",
  "Moderate",
  "High",
  "Severe",
  "No Travel",
  "unknown",
];

export const RISK_COLORS = {
  Low: "#16a34a",
  Moderate: "#eab308",
  High: "#f97316",
  Severe: "#dc2626",
  "No Travel": "#7f1d1d",
  unknown: "#64748b",
};

export const RISK_WEIGHTS = {
  Low: 0.1,
  Moderate: 0.38,
  High: 0.64,
  Severe: 0.86,
  "No Travel": 1.0,
  unknown: 0.12,
};

const RISK_PRIORITY = {
  unknown: 0,
  Low: 1,
  Moderate: 2,
  High: 3,
  Severe: 4,
  "No Travel": 5,
};

export function formatOffsetTime(baseTimeUtc, hourOffset) {
  if (!baseTimeUtc) return `+${hourOffset}h`;
  const baseMs = Date.parse(baseTimeUtc);
  if (Number.isNaN(baseMs)) return `+${hourOffset}h`;
  const target = new Date(baseMs + hourOffset * 3600 * 1000);
  const formatted = target.toLocaleString(undefined, {
    month: "short",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
  });
  return `+${hourOffset}h • ${formatted}`;
}

export function buildHeatmapGeoJson(corridorHeatmap, hourOffset) {
  if (!corridorHeatmap || !Array.isArray(corridorHeatmap.points)) {
    return { type: "FeatureCollection", features: [] };
  }
  const maxHour = corridorHeatmap.max_hour ?? 48;
  const clampedHour = Math.max(0, Math.min(maxHour, Math.round(hourOffset)));

  return {
    type: "FeatureCollection",
    features: corridorHeatmap.points.map((pt) => {
      const risk = pt.risks?.[clampedHour] || "unknown";
      return {
        type: "Feature",
        properties: {
          risk,
          weight: RISK_WEIGHTS[risk] ?? RISK_WEIGHTS.unknown,
        },
        geometry: {
          type: "Point",
          coordinates: [pt.lon, pt.lat],
        },
      };
    }),
  };
}

export function getPeakRiskForHour(corridorHeatmap, hourOffset) {
  if (!corridorHeatmap || !Array.isArray(corridorHeatmap.points) || corridorHeatmap.points.length === 0) {
    return "unknown";
  }
  const maxHour = corridorHeatmap.max_hour ?? 48;
  const clampedHour = Math.max(0, Math.min(maxHour, Math.round(hourOffset)));
  let peak = "Low";
  let hasKnown = false;

  for (const pt of corridorHeatmap.points) {
    const risk = pt.risks?.[clampedHour] || "unknown";
    if (risk !== "unknown") hasKnown = true;
    if ((RISK_PRIORITY[risk] ?? 0) > (RISK_PRIORITY[peak] ?? 0)) {
      peak = risk;
    }
  }
  return hasKnown ? peak : "unknown";
}

export function formatDuration(seconds) {
  if (seconds == null || Number.isNaN(Number(seconds))) return "—";
  const totalMinutes = Math.round(Number(seconds) / 60);
  const hours = Math.floor(totalMinutes / 60);
  const mins = totalMinutes % 60;
  if (hours === 0) return `${mins}m`;
  return `${hours}h ${mins}m`;
}

export function formatEta(isoString) {
  if (!isoString) return "—";
  const dt = new Date(isoString);
  if (Number.isNaN(dt.getTime())) return isoString;
  return dt.toLocaleString(undefined, {
    month: "short",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
  });
}

export function buildRoutesGeoJson(routes, selectedRouteId) {
  return {
    type: "FeatureCollection",
    features: (routes || []).map((route) => ({
      type: "Feature",
      properties: {
        id: route.id,
        name: route.name,
        rank: route.rank,
        isRecommended: Boolean(route.is_recommended),
        isSelected: route.id === selectedRouteId,
      },
      geometry: {
        type: "LineString",
        coordinates: route.coordinates || [],
      },
    })),
  };
}

export function buildCheckpointsGeoJson(routes, selectedRouteId) {
  const features = [];
  for (const route of routes || []) {
    const isSelected = route.id === selectedRouteId;
    for (const cp of route.checkpoints || []) {
      features.push({
        type: "Feature",
        properties: {
          routeId: route.id,
          routeName: route.name,
          isSelected,
          index: cp.index,
          distanceMiles: cp.distance_miles,
          eta: cp.eta,
          etaHourUtc: cp.eta_hour_utc,
          overallRisk: cp.overall_risk || "unknown",
          windRisk: cp.wind_risk || "unknown",
          rainRisk: cp.rain_risk || "unknown",
          snowRisk: cp.snow_risk || "unknown",
          windMph: cp.weather?.wind_mph ?? null,
          rainInHr: cp.weather?.rain_in_hr ?? null,
          snowInHr: cp.weather?.snow_in_hr ?? null,
          color: RISK_COLORS[cp.overall_risk] || RISK_COLORS.unknown,
        },
        geometry: {
          type: "Point",
          coordinates: [cp.lon, cp.lat],
        },
      });
    }
  }
  return {
    type: "FeatureCollection",
    features,
  };
}

export function computeRouteBounds(routes) {
  let minLon = Infinity;
  let minLat = Infinity;
  let maxLon = -Infinity;
  let maxLat = -Infinity;

  for (const route of routes || []) {
    for (const [lon, lat] of route.coordinates || []) {
      if (lon < minLon) minLon = lon;
      if (lat < minLat) minLat = lat;
      if (lon > maxLon) maxLon = lon;
      if (lat > maxLat) maxLat = lat;
    }
  }

  if (!Number.isFinite(minLon)) return null;
  return [
    [minLon, minLat],
    [maxLon, maxLat],
  ];
}
