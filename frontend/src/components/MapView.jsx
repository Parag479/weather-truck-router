import { useEffect, useRef } from "react";
import maplibregl from "maplibre-gl";
import "maplibre-gl/dist/maplibre-gl.css";
import {
  RISK_COLORS,
  RISK_LEVELS,
  buildCheckpointsGeoJson,
  buildRoutesGeoJson,
  computeRouteBounds,
  formatEta,
} from "../utils/riskStyles";

const BASEMAP_STYLE = "https://basemaps.cartocdn.com/gl/positron-gl-style/style.json";

const FALLBACK_OSM_STYLE = {
  version: 8,
  sources: {
    osm: {
      type: "raster",
      tiles: ["https://tile.openstreetmap.org/{z}/{x}/{y}.png"],
      tileSize: 256,
      attribution: "&copy; OpenStreetMap contributors",
    },
  },
  layers: [{ id: "osm-tiles", type: "raster", source: "osm" }],
};

function escapeHtml(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function formatWeatherVal(val, unit) {
  return val === null || val === undefined ? "Unknown" : `${val} ${unit}`;
}

function buildPopupHtml(props) {
  const color = RISK_COLORS[props.overallRisk] || RISK_COLORS.unknown;
  return `
    <div class="map-popup">
      <div class="popup-header">
        <strong>${escapeHtml(props.routeName)}</strong>
        <span class="popup-badge" style="background:${color}">${escapeHtml(props.overallRisk)}</span>
      </div>
      <div class="popup-meta">Mile ${Number(props.distanceMiles).toFixed(1)} &bull; ETA ${escapeHtml(formatEta(props.eta))}</div>
      <table class="popup-table">
        <tr><td>Wind</td><td>${escapeHtml(formatWeatherVal(props.windMph, "mph"))}</td><td>${escapeHtml(props.windRisk)}</td></tr>
        <tr><td>Rain</td><td>${escapeHtml(formatWeatherVal(props.rainInHr, "in/hr"))}</td><td>${escapeHtml(props.rainRisk)}</td></tr>
        <tr><td>Snow</td><td>${escapeHtml(formatWeatherVal(props.snowInHr, "in/hr"))}</td><td>${escapeHtml(props.snowRisk)}</td></tr>
      </table>
    </div>
  `;
}

export default function MapView({
  routes,
  selectedRouteId,
  onSelectRoute,
  heatmapGeoJson = null,
  showHeatmap = false,
}) {
  const containerRef = useRef(null);
  const mapRef = useRef(null);
  const loadedRef = useRef(false);
  const popupRef = useRef(null);
  const onSelectRouteRef = useRef(onSelectRoute);
  onSelectRouteRef.current = onSelectRoute;

  const latestDataRef = useRef({
    routes: [],
    selectedRouteId: null,
    heatmapGeoJson: null,
    showHeatmap: false,
  });
  latestDataRef.current = { routes, selectedRouteId, heatmapGeoJson, showHeatmap };

  const syncSourcesAndLayers = (map) => {
    if (!loadedRef.current) return;
    const {
      routes: curRoutes,
      selectedRouteId: curSelected,
      heatmapGeoJson: curHeatmap,
      showHeatmap: curShowHeatmap,
    } = latestDataRef.current;

    const routeSource = map.getSource("routes-source");
    if (routeSource) {
      routeSource.setData(buildRoutesGeoJson(curRoutes, curSelected));
    }
    const cpSource = map.getSource("checkpoints-source");
    if (cpSource) {
      cpSource.setData(buildCheckpointsGeoJson(curRoutes, curSelected));
    }
    const heatSource = map.getSource("corridor-heatmap-source");
    if (heatSource && curHeatmap) {
      heatSource.setData(curHeatmap);
    }
    if (map.getLayer("corridor-heatmap-layer")) {
      map.setLayoutProperty(
        "corridor-heatmap-layer",
        "visibility",
        curShowHeatmap && curHeatmap ? "visible" : "none"
      );
    }
  };

  useEffect(() => {
    if (!containerRef.current || mapRef.current) return;

    const map = new maplibregl.Map({
      container: containerRef.current,
      style: BASEMAP_STYLE,
      center: [-95.5, 39.5],
      zoom: 3.8,
    });
    map.addControl(new maplibregl.NavigationControl(), "top-right");
    mapRef.current = map;

    map.on("error", (e) => {
      if (e?.error?.message?.includes("style")) {
        map.setStyle(FALLBACK_OSM_STYLE);
      }
    });

    map.on("load", () => {
      loadedRef.current = true;

      map.addSource("corridor-heatmap-source", {
        type: "geojson",
        data: { type: "FeatureCollection", features: [] },
      });

      map.addLayer({
        id: "corridor-heatmap-layer",
        type: "heatmap",
        source: "corridor-heatmap-source",
        layout: { visibility: "none" },
        paint: {
          "heatmap-weight": ["coalesce", ["get", "weight"], 0.12],
          "heatmap-intensity": ["interpolate", ["linear"], ["zoom"], 3, 0.85, 7, 1.15, 11, 1.5],
          "heatmap-radius": ["interpolate", ["linear"], ["zoom"], 3, 18, 7, 30, 11, 46],
          "heatmap-opacity": 0.72,
          "heatmap-color": [
            "interpolate",
            ["linear"],
            ["heatmap-density"],
            0,
            "rgba(0,0,0,0)",
            0.2,
            "rgba(22, 163, 74, 0.55)",
            0.45,
            "rgba(234, 179, 8, 0.75)",
            0.68,
            "rgba(249, 115, 22, 0.85)",
            0.85,
            "rgba(220, 38, 38, 0.92)",
            1,
            "rgba(127, 29, 29, 0.98)",
          ],
        },
      });

      map.addSource("routes-source", {
        type: "geojson",
        data: { type: "FeatureCollection", features: [] },
      });

      map.addLayer({
        id: "routes-casing",
        type: "line",
        source: "routes-source",
        layout: { "line-join": "round", "line-cap": "round" },
        paint: {
          "line-color": "#ffffff",
          "line-width": ["case", ["get", "isSelected"], 8.5, 5.5],
          "line-opacity": ["case", ["get", "isSelected"], 0.95, 0.65],
        },
      });

      map.addLayer({
        id: "routes-line",
        type: "line",
        source: "routes-source",
        layout: { "line-join": "round", "line-cap": "round" },
        paint: {
          "line-color": [
            "case",
            ["get", "isSelected"],
            ["case", ["get", "isRecommended"], "#0f766e", "#2563eb"],
            "#94a3b8",
          ],
          "line-width": ["case", ["get", "isSelected"], 5.5, 3.2],
          "line-opacity": ["case", ["get", "isSelected"], 0.95, 0.75],
        },
      });

      map.addSource("checkpoints-source", {
        type: "geojson",
        data: { type: "FeatureCollection", features: [] },
      });

      map.addLayer({
        id: "checkpoints-circle",
        type: "circle",
        source: "checkpoints-source",
        paint: {
          "circle-radius": ["case", ["get", "isSelected"], 6.5, 4],
          "circle-color": ["get", "color"],
          "circle-stroke-width": ["case", ["get", "isSelected"], 2, 1],
          "circle-stroke-color": "#ffffff",
          "circle-opacity": ["case", ["get", "isSelected"], 0.96, 0.45],
        },
      });

      map.on("mouseenter", "checkpoints-circle", () => {
        map.getCanvas().style.cursor = "pointer";
      });
      map.on("mouseleave", "checkpoints-circle", () => {
        map.getCanvas().style.cursor = "";
      });
      map.on("mouseenter", "routes-line", () => {
        map.getCanvas().style.cursor = "pointer";
      });
      map.on("mouseleave", "routes-line", () => {
        map.getCanvas().style.cursor = "";
      });

      map.on("click", "checkpoints-circle", (e) => {
        const feature = e.features?.[0];
        if (!feature) return;
        const props = feature.properties;
        onSelectRouteRef.current?.(props.routeId);
        if (popupRef.current) popupRef.current.remove();
        popupRef.current = new maplibregl.Popup({ offset: 12 })
          .setLngLat(feature.geometry.coordinates)
          .setHTML(buildPopupHtml(props))
          .addTo(map);
      });

      map.on("click", "routes-line", (e) => {
        const feature = e.features?.[0];
        if (!feature) return;
        onSelectRouteRef.current?.(feature.properties.id);
      });

      syncSourcesAndLayers(map);
    });

    return () => {
      if (popupRef.current) popupRef.current.remove();
      map.remove();
      mapRef.current = null;
      loadedRef.current = false;
    };
  }, []);

  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    syncSourcesAndLayers(map);
  }, [routes, selectedRouteId, heatmapGeoJson, showHeatmap]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map || !routes || routes.length === 0) return;
    const bounds = computeRouteBounds(routes);
    if (bounds) {
      map.fitBounds(bounds, { padding: 60, maxZoom: 11, duration: 700 });
    }
  }, [routes]);

  return (
    <div className="map-wrapper">
      <div ref={containerRef} className="map-canvas" />
      <div className="map-legend">
        <div className="legend-title">Checkpoint Risk</div>
        <div className="legend-items">
          {RISK_LEVELS.map((level) => (
            <div key={level} className="legend-item">
              <span
                className="legend-dot"
                style={{ backgroundColor: RISK_COLORS[level] }}
              />
              <span>{level}</span>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
