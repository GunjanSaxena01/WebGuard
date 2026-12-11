import React, { useCallback, useEffect, useState } from "react";
import ResourceChart from "./ResourceChart.jsx";
import { API_BASE, formatMs } from "../utils/format.js";
import { DownloadIcon } from "./Icons.jsx";

const WINDOWS = [
  { label: "15m", hours: 0.25 },
  { label: "1h", hours: 1 },
  { label: "6h", hours: 6 },
  { label: "24h", hours: 24 },
];

export default function TelemetryTab({ data, onToast }) {
  const [hours, setHours] = useState(24);
  const [slaData, setSlaData] = useState(null);
  const [loading, setLoading] = useState(false);

  const loadSla = useCallback(async (winHours) => {
    setLoading(true);
    try {
      const res = await fetch(`${API_BASE}/api/sla?hours=${winHours}`);
      if (res.ok) {
        setSlaData(await res.json());
      }
    } catch {
      // Fallback to live dashboard snapshot
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadSla(hours);
  }, [hours, loadSla, data?.timestamp]);

  const sla = slaData?.sla || data?.sla || {};
  const history = slaData?.history?.length ? slaData.history : data?.history || [];
  const thresholds = data?.thresholds || { warning: 75, critical: 90 };
  const svcSla = sla.services || {};
  const resAvg = sla.resources_avg || {};

  const triggerExport = (fmt) => {
    const url = `${API_BASE}/api/export/history?format=${fmt}&hours=${hours}&limit=500`;
    window.open(url, "_blank", "noopener,noreferrer");
    onToast(`Exporting telemetry as ${fmt.toUpperCase()}`, "ok");
  };

  return (
    <div className="tab-stack">
      {/* Window & Export Toolbar */}
      <section className="panel compact-panel">
        <div className="daemon-strip">
          <div className="filter-pills">
            <span className="meta-lbl" style={{ marginRight: 6 }}>Window</span>
            {WINDOWS.map((w) => (
              <button
                key={w.label}
                type="button"
                className={`filter-pill ${hours === w.hours ? "is-active" : ""}`}
                onClick={() => setHours(w.hours)}
              >
                {w.label}
              </button>
            ))}
            {loading && <span className="muted small" style={{ marginLeft: 8 }}>Syncing...</span>}
          </div>

          <div className="export-actions">
            <button type="button" className="btn btn-secondary btn-sm" onClick={() => triggerExport("csv")}>
              <DownloadIcon size={14} /> Export CSV
            </button>
            <button type="button" className="btn btn-secondary btn-sm" onClick={() => triggerExport("json")}>
              <DownloadIcon size={14} /> Export JSON
            </button>
          </div>
        </div>
      </section>

      {/* SLA KPI Row */}
      <section className="kpi-grid">
        <div className="kpi-card">
          <span className="kpi-label">Overall SLA Availability</span>
          <div className="kpi-number mono">
            {sla.overall_availability_pct !== null && sla.overall_availability_pct !== undefined
              ? `${sla.overall_availability_pct}%`
              : "—"}
          </div>
          <span className="kpi-meta mono">
            Strict OK: {sla.strict_ok_pct ?? "—"}% · Samples: {sla.sample_count ?? 0}
          </span>
        </div>

        <div className="kpi-card">
          <span className="kpi-label">Mean CPU / RAM / Disk</span>
          <div className="kpi-number mono">
            {resAvg.cpu_percent ?? "—"}% / {resAvg.ram_percent ?? "—"}% / {resAvg.disk_percent ?? "—"}%
          </div>
          <span className="kpi-meta">Window average across collected snapshots</span>
        </div>

        <div className="kpi-card">
          <span className="kpi-label">State Distribution</span>
          <div className="kpi-number mono">
            {sla.state_distribution?.OK ?? 0} OK / {sla.state_distribution?.CRITICAL ?? 0} CRIT
          </div>
          <span className="kpi-meta mono">
            WARN: {sla.state_distribution?.WARNING ?? 0} · UNK: {sla.state_distribution?.UNKNOWN ?? 0}
          </span>
        </div>

        <div className="kpi-card">
          <span className="kpi-label">Telemetry Source</span>
          <div className="kpi-number">
            {(slaData?.source || data?.history_source) === "mysql" ? "MySQL Archive" : "Session Buffer"}
          </div>
          <span className="kpi-meta">Persisted in webguard.monitoring_history</span>
        </div>
      </section>

      {/* Charts */}
      <section className="two-col">
        <div className="panel">
          <div className="panel-header">
            <div>
              <h2>Resource Utilization History</h2>
              <p className="panel-note">CPU %, RAM %, and Disk % over selected window</p>
            </div>
          </div>
          <ResourceChart history={history} mode="resources" warn={thresholds.warning} crit={thresholds.critical} height={260} />
        </div>

        <div className="panel">
          <div className="panel-header">
            <div>
              <h2>Service Response Latency (ms)</h2>
              <p className="panel-note">Apache HTTP, Flask API, and MySQL query roundtrip times</p>
            </div>
          </div>
          <ResourceChart history={history} mode="latency" height={260} />
        </div>
      </section>

      {/* Per-Service SLA & Latency Breakdown */}
      <section className="panel">
        <div className="panel-header">
          <div>
            <h2>Per-Service Availability &amp; Latency Percentiles</h2>
            <p className="panel-note">Computed from MySQL monitoring_history snapshots</p>
          </div>
        </div>
        <div className="table-wrap">
          <table className="events-table">
            <thead>
              <tr>
                <th>Service Endpoint</th>
                <th>Availability (OK / Warn)</th>
                <th>Avg Latency</th>
                <th>P95 Latency</th>
              </tr>
            </thead>
            <tbody>
              {[
                { key: "apache", label: "Apache Web Server (:80)" },
                { key: "flask", label: "Flask Backend API (/health)" },
                { key: "mysql", label: "MySQL Database (:3306)" },
              ].map((row) => {
                const stats = svcSla[row.key] || {};
                const pct = stats.availability_pct;
                return (
                  <tr key={row.key}>
                    <td><strong>{row.label}</strong></td>
                    <td>
                      <div className="sla-bar-cell">
                        <div className="sla-mini-track">
                          <div className="sla-mini-fill" style={{ width: `${pct ?? 0}%` }} />
                        </div>
                        <span className="mono">{pct !== null && pct !== undefined ? `${pct}%` : "—"}</span>
                      </div>
                    </td>
                    <td className="mono">{formatMs(stats.avg_ms)}</td>
                    <td className="mono">{formatMs(stats.p95_ms)}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}
