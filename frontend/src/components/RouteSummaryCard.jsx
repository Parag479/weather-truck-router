import { Award, Clock, Navigation, ShieldAlert } from "lucide-react";
import { RISK_COLORS, formatDuration } from "../utils/riskStyles";

const SEGMENT_KEYS = [
  { key: "low_miles", label: "Low", color: RISK_COLORS.Low },
  { key: "moderate_miles", label: "Moderate", color: RISK_COLORS.Moderate },
  { key: "high_miles", label: "High", color: RISK_COLORS.High },
  { key: "severe_miles", label: "Severe", color: RISK_COLORS.Severe },
  { key: "no_travel_miles", label: "No Travel", color: RISK_COLORS["No Travel"] },
  { key: "unknown_miles", label: "unknown", color: RISK_COLORS.unknown },
];

export default function RouteSummaryCard({ route, isSelected, onSelect }) {
  const { summary } = route;
  const totalMiles = summary.total_miles || 1;

  return (
    <button
      type="button"
      className={`route-card ${isSelected ? "selected" : ""} ${
        route.is_recommended ? "recommended" : ""
      }`}
      onClick={() => onSelect(route.id)}
    >
      <div className="route-card-header">
        <div className="route-title-row">
          <span className="route-rank">#{route.rank}</span>
          <span className="route-name">{route.name}</span>
        </div>
        {route.is_recommended && (
          <span className="recommended-badge">
            <Award size={13} />
            Recommended
          </span>
        )}
      </div>

      <div className="route-metrics">
        <span className="metric-item">
          <Navigation size={14} />
          {summary.total_miles.toFixed(1)} mi
        </span>
        <span className="metric-item">
          <Clock size={14} />
          {formatDuration(summary.travel_time_seconds)}
        </span>
        <span className="metric-item">
          <ShieldAlert size={14} />
          Avg Risk:{" "}
          {summary.average_risk !== null ? summary.average_risk.toFixed(2) : "Unknown"}
        </span>
      </div>

      <div className="risk-bar" aria-label="Risk mileage breakdown">
        {SEGMENT_KEYS.map(({ key, label, color }) => {
          const miles = summary[key] || 0;
          if (miles <= 0) return null;
          const pct = Math.max(2, (miles / totalMiles) * 100);
          return (
            <div
              key={key}
              className="risk-bar-slice"
              style={{ width: `${pct}%`, backgroundColor: color }}
              title={`${label}: ${miles.toFixed(1)} mi`}
            />
          );
        })}
      </div>

      <div className="risk-chips">
        {SEGMENT_KEYS.map(({ key, label, color }) => {
          const miles = summary[key] || 0;
          if (miles <= 0 && (key === "unknown_miles" || key === "low_miles")) {
            if (key === "unknown_miles") return null;
          }
          if (miles <= 0 && key !== "no_travel_miles" && key !== "severe_miles" && key !== "high_miles") {
            return null;
          }
          return (
            <span key={key} className="risk-chip">
              <span className="chip-dot" style={{ backgroundColor: color }} />
              {label}: {miles.toFixed(1)} mi
            </span>
          );
        })}
      </div>
    </button>
  );
}
