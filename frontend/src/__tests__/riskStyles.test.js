import { describe, expect, it } from "vitest";
import {
  RISK_COLORS,
  RISK_WEIGHTS,
  buildCheckpointsGeoJson,
  buildHeatmapGeoJson,
  buildRoutesGeoJson,
  computeRouteBounds,
  formatDuration,
  getPeakRiskForHour,
} from "../utils/riskStyles";

describe("riskStyles helpers", () => {
  const sampleRoutes = [
    {
      id: "route-1",
      name: "Route 1",
      rank: 1,
      is_recommended: true,
      coordinates: [
        [-87.63, 41.88],
        [-89.4, 43.07],
      ],
      checkpoints: [
        {
          index: 0,
          lat: 41.88,
          lon: -87.63,
          distance_miles: 0,
          eta: "2026-12-08T12:00:00Z",
          eta_hour_utc: "2026-12-08T12:00",
          overall_risk: "Low",
          wind_risk: "Low",
          rain_risk: "Low",
          snow_risk: "Low",
          weather: { wind_mph: 10, rain_in_hr: 0, snow_in_hr: 0 },
        },
        {
          index: 1,
          lat: 43.07,
          lon: -89.4,
          distance_miles: 120,
          eta: "2026-12-08T14:00:00Z",
          eta_hour_utc: "2026-12-08T14:00",
          overall_risk: "unknown",
          wind_risk: "unknown",
          rain_risk: "unknown",
          snow_risk: "unknown",
          weather: { wind_mph: null, rain_in_hr: null, snow_in_hr: null },
        },
      ],
    },
  ];

  it("formats durations cleanly", () => {
    expect(formatDuration(5400)).toBe("1h 30m");
    expect(formatDuration(1800)).toBe("30m");
  });

  it("builds route and checkpoint GeoJSON with exact risk colors", () => {
    const routesGeo = buildRoutesGeoJson(sampleRoutes, "route-1");
    expect(routesGeo.features).toHaveLength(1);
    expect(routesGeo.features[0].properties.isSelected).toBe(true);

    const cpGeo = buildCheckpointsGeoJson(sampleRoutes, "route-1");
    expect(cpGeo.features).toHaveLength(2);
    expect(cpGeo.features[0].properties.color).toBe(RISK_COLORS.Low);
    expect(cpGeo.features[1].properties.color).toBe(RISK_COLORS.unknown);
  });

  it("computes bounding box across routes", () => {
    const bounds = computeRouteBounds(sampleRoutes);
    expect(bounds).toEqual([
      [-89.4, 41.88],
      [-87.63, 43.07],
    ]);
  });

  it("builds 0-48h heatmap GeoJSON and peak risk purely client-side", () => {
    const corridorHeatmap = {
      base_time_utc: "2026-12-08T12:00:00+00:00",
      max_hour: 48,
      points: [
        { lat: 41.88, lon: -87.63, risks: ["Low", "High", "No Travel"] },
        { lat: 43.07, lon: -89.4, risks: ["Moderate", "Low", "unknown"] },
      ],
    };

    const h0 = buildHeatmapGeoJson(corridorHeatmap, 0);
    expect(h0.features).toHaveLength(2);
    expect(h0.features[0].properties.weight).toBe(RISK_WEIGHTS.Low);
    expect(getPeakRiskForHour(corridorHeatmap, 0)).toBe("Moderate");

    const h2 = buildHeatmapGeoJson(corridorHeatmap, 2);
    expect(h2.features[0].properties.risk).toBe("No Travel");
    expect(h2.features[0].properties.weight).toBe(RISK_WEIGHTS["No Travel"]);
    expect(getPeakRiskForHour(corridorHeatmap, 2)).toBe("No Travel");
  });
});
