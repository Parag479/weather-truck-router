import { useEffect, useMemo, useState } from "react";
import { AlertTriangle, Truck } from "lucide-react";
import HeatmapControls from "./components/HeatmapControls";
import LocationInput from "./components/LocationInput";
import MapView from "./components/MapView";
import RouteSummaryCard from "./components/RouteSummaryCard";
import { analyzeRoutes } from "./utils/api";
import { RISK_COLORS, buildHeatmapGeoJson, formatEta } from "./utils/riskStyles";

function getDefaultLocalDateTime() {
  const now = new Date();
  now.setMinutes(0, 0, 0);
  const offsetMs = now.getTimezoneOffset() * 60000;
  return new Date(now.getTime() - offsetMs).toISOString().slice(0, 16);
}

export default function App() {
  const [origin, setOrigin] = useState({ label: "", lat: null, lon: null });
  const [destination, setDestination] = useState({ label: "", lat: null, lon: null });
  const [departureLocal, setDepartureLocal] = useState(getDefaultLocalDateTime);
  const [loadWeightLb, setLoadWeightLb] = useState("42000");
  const [sampleInterval, setSampleInterval] = useState(25);

  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [result, setResult] = useState(null);
  const [selectedRouteId, setSelectedRouteId] = useState(null);

  const [forecastHour, setForecastHour] = useState(0);
  const [showHeatmap, setShowHeatmap] = useState(true);
  const [isPlaying, setIsPlaying] = useState(false);

  const routes = result?.routes || [];
  const corridorHeatmap = result?.corridor_heatmap || null;

  const selectedRoute = useMemo(
    () => routes.find((r) => r.id === selectedRouteId) || routes[0] || null,
    [routes, selectedRouteId]
  );

  // Purely client-side memoized GeoJSON generation: zero API calls on slider move
  const heatmapGeoJson = useMemo(
    () => buildHeatmapGeoJson(corridorHeatmap, forecastHour),
    [corridorHeatmap, forecastHour]
  );

  useEffect(() => {
    if (!isPlaying || !showHeatmap || !corridorHeatmap) return;
    const maxHour = corridorHeatmap.max_hour ?? 48;
    const timer = setInterval(() => {
      setForecastHour((prev) => (prev >= maxHour ? 0 : prev + 1));
    }, 350);
    return () => clearInterval(timer);
  }, [isPlaying, showHeatmap, corridorHeatmap]);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError("");
    setIsPlaying(false);

    const weightNum = Number(loadWeightLb);
    if (!Number.isFinite(weightNum) || weightNum < 0) {
      setError("Please enter a valid non-negative load weight in lb.");
      return;
    }

    const departDate = new Date(departureLocal);
    if (Number.isNaN(departDate.getTime())) {
      setError("Please enter a valid departure date and time.");
      return;
    }

    const payload = {
      origin:
        origin.lat !== null && origin.lon !== null
          ? origin
          : origin.label.trim(),
      destination:
        destination.lat !== null && destination.lon !== null
          ? destination
          : destination.label.trim(),
      departure_time: departDate.toISOString(),
      load_weight_lb: weightNum,
      sample_interval_miles: sampleInterval,
    };

    setLoading(true);
    try {
      const data = await analyzeRoutes(payload);
      setResult(data);
      setSelectedRouteId(
        data.recommended_route_id || data.routes?.[0]?.id || null
      );
      setForecastHour(0);
      setShowHeatmap(true);
    } catch (err) {
      setError(err.message || "Failed to analyze truck routes.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="app-shell">
      <header className="app-header">
        <div className="brand">
          <Truck size={22} />
          <div>
            <h1>Spotter Weather-Aware Truck Router</h1>
            <p>Route safety, ETA forecast &amp; 0–48h corridor heatmap</p>
          </div>
        </div>
      </header>

      <main className="app-main">
        <aside className="sidebar">
          <form className="trip-form" onSubmit={handleSubmit}>
            <LocationInput
              id="origin-input"
              label="Origin"
              placeholder="e.g. Chicago, IL"
              value={origin}
              onChange={setOrigin}
            />
            <LocationInput
              id="destination-input"
              label="Destination"
              placeholder="e.g. Minneapolis, MN"
              value={destination}
              onChange={setDestination}
            />

            <div className="form-row">
              <div className="field-group">
                <label className="field-label" htmlFor="departure-input">
                  Departure
                </label>
                <input
                  id="departure-input"
                  type="datetime-local"
                  className="text-input"
                  value={departureLocal}
                  onChange={(e) => setDepartureLocal(e.target.value)}
                  required
                />
              </div>

              <div className="field-group">
                <label className="field-label" htmlFor="load-input">
                  Load Weight (lb)
                </label>
                <input
                  id="load-input"
                  type="number"
                  min="0"
                  step="500"
                  className="text-input"
                  value={loadWeightLb}
                  onChange={(e) => setLoadWeightLb(e.target.value)}
                  required
                />
              </div>
            </div>

            <div className="field-group">
              <span className="field-label">Checkpoint Sampling Interval</span>
              <div className="interval-toggle" role="group" aria-label="Sampling interval">
                {[10, 25, 50].map((miles) => (
                  <button
                    key={miles}
                    type="button"
                    className={`interval-btn ${sampleInterval === miles ? "active" : ""}`}
                    onClick={() => setSampleInterval(miles)}
                  >
                    {miles} mi
                  </button>
                ))}
              </div>
            </div>

            {error && (
              <div className="error-banner" role="alert">
                <AlertTriangle size={16} />
                <span>{error}</span>
              </div>
            )}

            <button type="submit" className="submit-btn" disabled={loading}>
              {loading ? "Analyzing Routes & Weather..." : "Find Safest Route"}
            </button>
          </form>

          {routes.length > 0 && (
            <section className="results-section">
              <h2 className="section-heading">Route Options ({routes.length})</h2>
              <div className="route-list">
                {routes.map((route) => (
                  <RouteSummaryCard
                    key={route.id}
                    route={route}
                    isSelected={selectedRoute?.id === route.id}
                    onSelect={setSelectedRouteId}
                  />
                ))}
              </div>
            </section>
          )}

          {selectedRoute && (
            <section className="checkpoints-section">
              <h2 className="section-heading">
                {selectedRoute.name} Checkpoints ({selectedRoute.checkpoints.length})
              </h2>
              <div className="checkpoint-list">
                {selectedRoute.checkpoints.map((cp) => (
                  <div key={cp.index} className="checkpoint-row">
                    <div className="cp-top">
                      <span className="cp-mile">Mile {cp.distance_miles.toFixed(1)}</span>
                      <span className="cp-eta">{formatEta(cp.eta)}</span>
                      <span
                        className="cp-badge"
                        style={{
                          backgroundColor:
                            RISK_COLORS[cp.overall_risk] || RISK_COLORS.unknown,
                        }}
                      >
                        {cp.overall_risk}
                      </span>
                    </div>
                    <div className="cp-weather">
                      <span>
                        Wind:{" "}
                        {cp.weather?.wind_mph !== null && cp.weather?.wind_mph !== undefined
                          ? `${cp.weather.wind_mph} mph`
                          : "Unknown"}
                      </span>
                      <span>
                        Rain:{" "}
                        {cp.weather?.rain_in_hr !== null && cp.weather?.rain_in_hr !== undefined
                          ? `${cp.weather.rain_in_hr} in/hr`
                          : "Unknown"}
                      </span>
                      <span>
                        Snow:{" "}
                        {cp.weather?.snow_in_hr !== null && cp.weather?.snow_in_hr !== undefined
                          ? `${cp.weather.snow_in_hr} in/hr`
                          : "Unknown"}
                      </span>
                    </div>
                  </div>
                ))}
              </div>
            </section>
          )}
        </aside>

        <section className="map-section">
          <MapView
            routes={routes}
            selectedRouteId={selectedRoute?.id || null}
            onSelectRoute={setSelectedRouteId}
            heatmapGeoJson={heatmapGeoJson}
            showHeatmap={showHeatmap}
          />
          <HeatmapControls
            corridorHeatmap={corridorHeatmap}
            forecastHour={forecastHour}
            onHourChange={(hour) => {
              setIsPlaying(false);
              setForecastHour(hour);
            }}
            showHeatmap={showHeatmap}
            onToggleHeatmap={(checked) => {
              setShowHeatmap(checked);
              if (!checked) setIsPlaying(false);
            }}
            isPlaying={isPlaying}
            onTogglePlay={() => setIsPlaying((prev) => !prev)}
          />
        </section>
      </main>
    </div>
  );
}
