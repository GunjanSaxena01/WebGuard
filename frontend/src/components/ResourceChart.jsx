import React, { useMemo, useState } from "react";
import { formatShortTime } from "../utils/format.js";

const SERIES_CONFIG = {
  resources: [
    { key: "cpu_percent", label: "CPU %", color: "#38bdf8", unit: "%" },
    { key: "ram_percent", label: "RAM %", color: "#a78bfa", unit: "%" },
    { key: "disk_percent", label: "Disk %", color: "#34d399", unit: "%" },
  ],
  latency: [
    { key: "apache_response_ms", label: "Apache", color: "#38bdf8", unit: "ms" },
    { key: "flask_response_ms", label: "Flask API", color: "#34d399", unit: "ms" },
    { key: "mysql_response_ms", label: "MySQL", color: "#f59e0b", unit: "ms" },
  ],
};

/**
 * Interactive SVG Multi-Series Telemetry Chart with crosshair hover tooltip,
 * area gradients, and series visibility toggles.
 */
export default function ResourceChart({
  history = [],
  mode = "resources",
  warn = 75,
  crit = 90,
  height = 240,
}) {
  const seriesDefs = SERIES_CONFIG[mode] || SERIES_CONFIG.resources;
  const [hiddenKeys, setHiddenKeys] = useState({});
  const [hoverIdx, setHoverIdx] = useState(null);

  const width = 720;
  const padLeft = 48;
  const padRight = 18;
  const padTop = 16;
  const padBottom = 30;
  const plotWidth = width - padLeft - padRight;
  const plotHeight = height - padTop - padBottom;

  const yMax = useMemo(() => {
    if (mode === "resources") return 100;
    let maxVal = 10;
    for (const row of history) {
      for (const s of seriesDefs) {
        if (hiddenKeys[s.key]) continue;
        const v = Number(row?.[s.key]);
        if (Number.isFinite(v) && v > maxVal) maxVal = v;
      }
    }
    return Math.ceil((maxVal * 1.2) / 10) * 10;
  }, [history, mode, seriesDefs, hiddenKeys]);

  if (!history.length) {
    return (
      <div className="chart-empty">
        Waiting for telemetry snapshots... Click <strong>Collect Now</strong> or wait for the next interval.
      </div>
    );
  }

  const xFor = (idx) => {
    if (history.length === 1) return padLeft + plotWidth / 2;
    return padLeft + (idx / (history.length - 1)) * plotWidth;
  };

  const yFor = (val) => {
    const num = Number(val);
    if (!Number.isFinite(num)) return padTop + plotHeight;
    const clamped = Math.max(0, Math.min(yMax, num));
    return padTop + plotHeight - (clamped / yMax) * plotHeight;
  };

  const buildLinePath = (key) => {
    const pts = [];
    history.forEach((point, idx) => {
      const raw = point?.[key];
      if (raw === null || raw === undefined || Number.isNaN(Number(raw))) return;
      pts.push({ x: xFor(idx), y: yFor(raw) });
    });
    if (!pts.length) return "";
    return pts.map((p, i) => `${i === 0 ? "M" : "L"} ${p.x.toFixed(1)} ${p.y.toFixed(1)}`).join(" ");
  };

  const buildAreaPath = (key) => {
    const pts = [];
    history.forEach((point, idx) => {
      const raw = point?.[key];
      if (raw === null || raw === undefined || Number.isNaN(Number(raw))) return;
      pts.push({ x: xFor(idx), y: yFor(raw) });
    });
    if (pts.length < 2) return "";
    const baseline = padTop + plotHeight;
    const line = pts.map((p, i) => `${i === 0 ? "M" : "L"} ${p.x.toFixed(1)} ${p.y.toFixed(1)}`).join(" ");
    return `${line} L ${pts[pts.length - 1].x.toFixed(1)} ${baseline} L ${pts[0].x.toFixed(1)} ${baseline} Z`;
  };

  const gridLevels = [0, 0.25, 0.5, 0.75, 1].map((r) => Math.round(r * yMax));
  const firstLabel = formatShortTime(history[0]?.recorded_at);
  const midLabel = history.length > 2 ? formatShortTime(history[Math.floor(history.length / 2)]?.recorded_at) : "";
  const lastLabel = history.length > 1 ? formatShortTime(history[history.length - 1]?.recorded_at) : "";

  const toggleSeries = (key) => {
    setHiddenKeys((prev) => ({ ...prev, [key]: !prev[key] }));
  };

  const handleMouseMove = (e) => {
    const svgRect = e.currentTarget.getBoundingClientRect();
    if (!svgRect.width) return;
    const relX = ((e.clientX - svgRect.left) / svgRect.width) * width;
    const clampedX = Math.max(padLeft, Math.min(width - padRight, relX));
    if (history.length === 1) {
      setHoverIdx(0);
      return;
    }
    const ratio = (clampedX - padLeft) / plotWidth;
    const idx = Math.round(ratio * (history.length - 1));
    setHoverIdx(Math.max(0, Math.min(history.length - 1, idx)));
  };

  const hoveredPoint = hoverIdx !== null ? history[hoverIdx] : null;
  const hoverX = hoverIdx !== null ? xFor(hoverIdx) : 0;
  const tooltipLeftPct = hoverIdx !== null ? ((hoverX / width) * 100) : 0;

  return (
    <div className="chart-wrapper">
      <div className="chart-legend">
        {seriesDefs.map((s) => {
          const isHidden = Boolean(hiddenKeys[s.key]);
          const latestVal = history[history.length - 1]?.[s.key];
          return (
            <button
              key={s.key}
              type="button"
              onClick={() => toggleSeries(s.key)}
              className={`legend-toggle ${isHidden ? "is-hidden" : ""}`}
              title="Click to toggle series"
            >
              <span className="legend-dot" style={{ backgroundColor: s.color }} />
              <span>{s.label}</span>
              <span className="legend-val mono">
                {latestVal !== null && latestVal !== undefined ? `${Number(latestVal).toFixed(1)}${s.unit}` : "—"}
              </span>
            </button>
          );
        })}

        {mode === "resources" && (
          <span className="legend-item muted mono">
            Warn {warn}% · Crit {crit}%
          </span>
        )}
      </div>

      <div className="chart-stage">
        <svg
          viewBox={`0 0 ${width} ${height}`}
          className="chart-svg"
          role="img"
          aria-label={mode === "resources" ? "Resource utilization history" : "Service latency history"}
          onMouseMove={handleMouseMove}
          onMouseLeave={() => setHoverIdx(null)}
        >
          <defs>
            {seriesDefs.map((s) => (
              <linearGradient key={s.key} id={`grad-${mode}-${s.key}`} x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stopColor={s.color} stopOpacity="0.22" />
                <stop offset="100%" stopColor={s.color} stopOpacity="0.0" />
              </linearGradient>
            ))}
          </defs>

          {gridLevels.map((lvl) => {
            const y = yFor(lvl);
            return (
              <g key={lvl}>
                <line x1={padLeft} y1={y} x2={width - padRight} y2={y} className="chart-grid" />
                <text x={padLeft - 8} y={y + 4} textAnchor="end" className="chart-axis-text">
                  {lvl}{mode === "resources" ? "%" : "ms"}
                </text>
              </g>
            );
          })}

          {mode === "resources" && (
            <>
              <line x1={padLeft} y1={yFor(warn)} x2={width - padRight} y2={yFor(warn)} className="chart-threshold warn" />
              <line x1={padLeft} y1={yFor(crit)} x2={width - padRight} y2={yFor(crit)} className="chart-threshold crit" />
            </>
          )}

          {seriesDefs.map((s) => {
            if (hiddenKeys[s.key]) return null;
            const area = buildAreaPath(s.key);
            const line = buildLinePath(s.key);
            return (
              <g key={s.key}>
                {area && <path d={area} fill={`url(#grad-${mode}-${s.key})`} />}
                {line && (
                  <path
                    d={line}
                    fill="none"
                    stroke={s.color}
                    strokeWidth="2.2"
                    strokeLinecap="round"
                    strokeLinejoin="round"
                  />
                )}
              </g>
            );
          })}

          {hoverIdx !== null && (
            <g>
              <line
                x1={hoverX}
                y1={padTop}
                x2={hoverX}
                y2={padTop + plotHeight}
                stroke="#64748b"
                strokeWidth="1"
                strokeDasharray="3 3"
              />
              {seriesDefs.map((s) => {
                if (hiddenKeys[s.key]) return null;
                const val = hoveredPoint?.[s.key];
                if (val === null || val === undefined) return null;
                return (
                  <circle
                    key={s.key}
                    cx={hoverX}
                    cy={yFor(val)}
                    r="4.5"
                    fill={s.color}
                    stroke="#070b14"
                    strokeWidth="2"
                  />
                );
              })}
            </g>
          )}

          <text x={padLeft} y={height - 6} textAnchor="start" className="chart-axis-text">
            {firstLabel}
          </text>
          {midLabel && (
            <text x={padLeft + plotWidth / 2} y={height - 6} textAnchor="middle" className="chart-axis-text">
              {midLabel}
            </text>
          )}
          {lastLabel && (
            <text x={width - padRight} y={height - 6} textAnchor="end" className="chart-axis-text">
              {lastLabel}
            </text>
          )}
        </svg>

        {hoveredPoint && (
          <div
            className="chart-tooltip"
            style={{
              left: tooltipLeftPct > 68 ? "auto" : `${Math.min(82, Math.max(8, tooltipLeftPct))}%`,
              right: tooltipLeftPct > 68 ? `${Math.max(4, 100 - tooltipLeftPct + 2)}%` : "auto",
            }}
          >
            <div className="tooltip-time mono">{formatShortTime(hoveredPoint.recorded_at)}</div>
            {seriesDefs.map((s) => {
              if (hiddenKeys[s.key]) return null;
              const v = hoveredPoint[s.key];
              return (
                <div key={s.key} className="tooltip-row">
                  <span className="legend-dot" style={{ backgroundColor: s.color }} />
                  <span>{s.label}</span>
                  <strong className="mono">
                    {v !== null && v !== undefined ? `${Number(v).toFixed(1)}${s.unit}` : "—"}
                  </strong>
                </div>
              );
            })}
          </div>
        )}
      </div>
    </div>
  );
}
