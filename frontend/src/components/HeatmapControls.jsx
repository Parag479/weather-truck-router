import { Flame, Pause, Play } from "lucide-react";
import { RISK_COLORS, formatOffsetTime, getPeakRiskForHour } from "../utils/riskStyles";

export default function HeatmapControls({
  corridorHeatmap,
  forecastHour,
  onHourChange,
  showHeatmap,
  onToggleHeatmap,
  isPlaying,
  onTogglePlay,
}) {
  if (!corridorHeatmap || !corridorHeatmap.points?.length) {
    return null;
  }

  const maxHour = corridorHeatmap.max_hour ?? 48;
  const peakRisk = getPeakRiskForHour(corridorHeatmap, forecastHour);

  return (
    <div className="heatmap-panel">
      <div className="heatmap-top-row">
        <div className="heatmap-title-group">
          <Flame size={16} className="heatmap-icon" />
          <span className="heatmap-title">0–{maxHour}h Corridor Weather Heatmap</span>
          <span
            className="heatmap-peak-badge"
            style={{ backgroundColor: RISK_COLORS[peakRisk] || RISK_COLORS.unknown }}
          >
            Peak: {peakRisk}
          </span>
        </div>

        <label className="heatmap-toggle">
          <input
            type="checkbox"
            checked={showHeatmap}
            onChange={(e) => onToggleHeatmap(e.target.checked)}
          />
          <span>Show Heatmap</span>
        </label>
      </div>

      <div className="heatmap-slider-row">
        <button
          type="button"
          className="play-btn"
          onClick={onTogglePlay}
          aria-label={isPlaying ? "Pause forecast animation" : "Play forecast animation"}
          disabled={!showHeatmap}
        >
          {isPlaying ? <Pause size={15} /> : <Play size={15} />}
        </button>

        <input
          type="range"
          className="forecast-slider"
          min={0}
          max={maxHour}
          step={1}
          value={forecastHour}
          onChange={(e) => onHourChange(Number(e.target.value))}
          disabled={!showHeatmap}
          aria-label="0 to 48 hour corridor forecast slider"
        />

        <span className="forecast-time-label">
          {formatOffsetTime(corridorHeatmap.base_time_utc, forecastHour)}
        </span>
      </div>
    </div>
  );
}
