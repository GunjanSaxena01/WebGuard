import React from "react";
import ResourceChart from "./ResourceChart.jsx";
import { formatDuration, formatMs, formatRelativeTime, formatTimestamp, statusClass } from "../utils/format.js";
import { CpuIcon, NetworkIcon, RefreshIcon, ServerIcon, ShieldCheckIcon } from "./Icons.jsx";

export default function OverviewTab({
  data,
  onSelectService,
  onNavigate,
  onFilterAndOpenServices,
  onForceAllChecks,
  busyAction,
}) {
  const resources = data?.resources || {};
  const summary = data?.summary || {};
  const services = data?.services || [];
  const nagios = data?.nagios || {};
  const sla = data?.sla || {};
  const thresholds = data?.thresholds || { warning: 75, critical: 90 };
  const events = data?.events || [];
  const history = data?.history || [];
  const perCore = resources.cpu_per_core || [];

  const healthColor =
    data?.overall_status === "OK"
      ? "hero-ok"
      : data?.overall_status === "WARNING"
      ? "hero-warn"
      : data?.overall_status === "CRITICAL"
      ? "hero-crit"
      : "hero-unknown";

  return (
    <div className="tab-stack">
      {/* Executive NOC Status Hero */}
      <section className={`noc-hero ${healthColor}`}>
        <div className="noc-hero-left">
          <div className="noc-hero-status-row">
            <span className={`pulse-dot ${statusClass(data?.overall_status)}`} />
            <span className={`pill pill-lg ${statusClass(data?.overall_status)}`}>
              SYSTEM {data?.overall_status || "UNKNOWN"}
            </span>
            <span className="hero-host mono">
              {resources.hostname || "webguard-ubuntu"} · {resources.os || "Ubuntu Linux"}
              {resources.arch ? ` (${resources.arch})` : ""}
            </span>
          </div>
          <p className="hero-sub">
            Uptime <strong className="mono">{formatDuration(resources.uptime_seconds)}</strong>
            {" · "}
            Load Avg:{" "}
            <strong className="mono">
              {Array.isArray(resources.load_avg) ? resources.load_avg.join(" / ") : "N/A (Windows dev)"}
            </strong>
            {" · "}
            Processes: <strong className="mono">{resources.process_count ?? "—"}</strong>
            {" · "}
            Last sample: <strong className="mono">{formatRelativeTime(data?.timestamp)}</strong>
          </p>
        </div>

        <div className="noc-hero-actions">
          <button
            type="button"
            className="btn btn-secondary"
            disabled={busyAction}
            onClick={onForceAllChecks}
          >
            <RefreshIcon size={15} /> Force All Nagios Checks
          </button>
          <button type="button" className="btn btn-ghost" onClick={() => onNavigate("stack")}>
            IaC Stack Topology &rarr;
          </button>
        </div>
      </section>

      {/* 4 Nagios Exit-Code Counters */}
      <section className="result-states-grid" aria-label="Nagios Monitoring Result States">
        {[
          { key: "OK", code: "Exit Code 0", count: summary.ok_count ?? 0, desc: "Healthy & within SLA thresholds", cls: "state-ok" },
          { key: "WARNING", code: "Exit Code 1", count: summary.warning_count ?? 0, desc: "Threshold or latency warning", cls: "state-warning" },
          { key: "CRITICAL", code: "Exit Code 2", count: summary.critical_count ?? 0, desc: "Service down or critical limit", cls: "state-critical" },
          { key: "UNKNOWN", code: "Exit Code 3", count: summary.unknown_count ?? 0, desc: "Missing credentials or config", cls: "state-unknown" },
        ].map((item) => (
          <button
            key={item.key}
            type="button"
            className={`result-state-card ${item.cls} clickable-card`}
            onClick={() => onFilterAndOpenServices(item.key)}
          >
            <div className="result-state-head">
              <span className={`pill ${statusClass(item.key)}`}>{item.key}</span>
              <span className="result-code mono">{item.code}</span>
            </div>
            <div className="result-count mono">{item.count}</div>
            <span className="result-desc">{item.desc}</span>
          </button>
        ))}
      </section>

      {/* Operational KPI Strip */}
      <section className="kpi-grid">
        <div className="kpi-card">
          <div className="kpi-head">
            <span className="kpi-label">Window SLA Availability</span>
            <ShieldCheckIcon size={16} className="kpi-icon" />
          </div>
          <div className="kpi-number mono">
            {sla.overall_availability_pct !== null && sla.overall_availability_pct !== undefined
              ? `${sla.overall_availability_pct}%`
              : "Collecting..."}
          </div>
          <span className="kpi-meta">
            {sla.sample_count || 0} samples ({data?.history_source === "mysql" ? "MySQL" : "Session"}) ·{" "}
            {sla.incident_count || 0} alerts
          </span>
        </div>

        <div className="kpi-card">
          <div className="kpi-head">
            <span className="kpi-label">Nagios Core 4.x Engine</span>
            <ServerIcon size={16} className="kpi-icon" />
          </div>
          <div className="kpi-number">
            {nagios.available ? `Online · v${nagios.program?.version || "4.x"}` : "Standby (Dev Host)"}
          </div>
          <span className="kpi-meta mono">
            {nagios.available
              ? `PID ${nagios.program?.nagios_pid || "—"} · cmd pipe ${nagios.cmd_pipe_available ? "ready" : "inactive"}`
              : "Awaiting /usr/local/nagios/var/status.dat"}
          </span>
        </div>

        <div className="kpi-card">
          <div className="kpi-head">
            <span className="kpi-label">MySQL Persistence</span>
            <CpuIcon size={16} className="kpi-icon" />
          </div>
          <div className="kpi-number">
            {data?.database?.connected ? "Connected" : "Disconnected"}
          </div>
          <span className="kpi-meta mono">
            Latency: {formatMs(data?.database?.response_ms)} · Threads:{" "}
            {data?.database?.threads_connected ?? "—"}
          </span>
        </div>

        <div className="kpi-card">
          <div className="kpi-head">
            <span className="kpi-label">Network I/O Throughput</span>
            <NetworkIcon size={16} className="kpi-icon" />
          </div>
          <div className="kpi-number mono">
            {resources.net_rx_kbps ?? 0} / {resources.net_tx_kbps ?? 0} KB/s
          </div>
          <span className="kpi-meta mono">
            RX {resources.net_recv_mb ?? 0} MB · TX {resources.net_sent_mb ?? 0} MB · Err:{" "}
            {(resources.net_err_in || 0) + (resources.net_err_out || 0)}
          </span>
        </div>
      </section>

      {/* 7-Target Service Matrix */}
      <section className="panel">
        <div className="panel-header">
          <div>
            <h2>Monitored Targets Matrix ({services.length})</h2>
            <p className="panel-note">
              Click any service card to inspect Nagios status.dat telemetry, perfdata, or execute external commands
            </p>
          </div>
          <button type="button" className="btn btn-ghost" onClick={() => onNavigate("services")}>
            Detailed Table &rarr;
          </button>
        </div>

        <div className="service-grid">
          {services.map((svc) => (
            <article
              key={svc.name}
              className={`service-card clickable-card ${svc.status === "CRITICAL" ? "card-crit" : svc.status === "WARNING" ? "card-warn" : ""}`}
              onClick={() => onSelectService(svc)}
              role="button"
              tabIndex={0}
              onKeyDown={(e) => {
                if (e.key === "Enter" || e.key === " ") onSelectService(svc);
              }}
            >
              <div className="service-card-top">
                <div>
                  <span className="service-category">{svc.category}</span>
                  <h3>{svc.name}</h3>
                </div>
                <span className={`pill ${statusClass(svc.status)}`}>{svc.status}</span>
              </div>

              <div className="service-metric-row">
                <span className="service-metric mono">{svc.metric_value}</span>
                <div className="service-badges">
                  {svc.acknowledged && <span className="badge badge-info">ACK</span>}
                  {svc.nagios_state_type && <span className="badge badge-neutral">{svc.nagios_state_type}</span>}
                </div>
              </div>

              <p className="service-msg">{svc.live_message}</p>

              <div className="service-nagios">
                <span className="muted">Nagios:</span>{" "}
                {svc.nagios_status ? (
                  <>
                    <span className={`inline-state ${statusClass(svc.nagios_status)}`}>
                      {svc.nagios_status}
                    </span>{" "}
                    <span className="mono small">({svc.nagios_attempt || "1/1"})</span>
                  </>
                ) : (
                  <span className="muted">Ubuntu Nagios standby</span>
                )}
              </div>
            </article>
          ))}
        </div>
      </section>

      {/* Host Resources + Interactive Charts */}
      <section className="two-col">
        <div className="panel">
          <div className="panel-header">
            <div>
              <h2>Host Resource Telemetry</h2>
              <p className="panel-note">
                Thresholds: Warn &ge; {thresholds.warning}% · Crit &ge; {thresholds.critical}%
              </p>
            </div>
          </div>

          <div className="resource-bars">
            {[
              {
                label: "CPU Utilization",
                pct: resources.cpu_percent ?? 0,
                detail: `${resources.cpu_cores || 1} cores${resources.cpu_freq_mhz ? ` @ ${resources.cpu_freq_mhz} MHz` : ""}`,
                cls: "cpu",
              },
              {
                label: "Physical Memory (RAM)",
                pct: resources.ram_percent ?? 0,
                detail: `${resources.ram_used_gb ?? 0} / ${resources.ram_total_gb ?? 0} GB (${resources.ram_available_gb ?? 0} GB avail)`,
                cls: "ram",
              },
              {
                label: "Swap Memory",
                pct: resources.swap_percent ?? 0,
                detail: `${resources.swap_used_gb ?? 0} / ${resources.swap_total_gb ?? 0} GB`,
                cls: "swap",
              },
              {
                label: `Disk Usage (${resources.disk_path || "/"})`,
                pct: resources.disk_percent ?? 0,
                detail: `${resources.disk_used_gb ?? 0} / ${resources.disk_total_gb ?? 0} GB (${resources.disk_free_gb ?? 0} GB free)`,
                cls: "disk",
              },
            ].map((item) => (
              <div key={item.label} className="meter-row">
                <div className="meter-labels">
                  <span>{item.label}</span>
                  <span className="mono small">
                    <strong>{item.pct}%</strong> · {item.detail}
                  </span>
                </div>
                <div className="meter-track">
                  <div
                    className={`meter-fill ${item.cls} ${
                      item.pct >= thresholds.critical
                        ? "over-crit"
                        : item.pct >= thresholds.warning
                        ? "over-warn"
                        : ""
                    }`}
                    style={{ width: `${Math.min(100, Math.max(0, item.pct))}%` }}
                  />
                </div>
              </div>
            ))}
          </div>

          {perCore.length > 0 && (
            <div className="per-core-box">
              <div className="per-core-title">
                <span>Per-Core CPU Load ({perCore.length} logical)</span>
                {resources.disk_read_mb !== null && (
                  <span className="mono small muted">
                    Disk I/O: R {resources.disk_read_mb} MB / W {resources.disk_write_mb} MB
                  </span>
                )}
              </div>
              <div className="per-core-grid">
                {perCore.map((val, idx) => (
                  <div key={idx} className="core-chip">
                    <span className="core-id mono">C{idx}</span>
                    <div className="core-bar-track">
                      <div
                        className="core-bar-fill"
                        style={{
                          width: `${Math.min(100, val)}%`,
                          backgroundColor:
                            val >= thresholds.critical
                              ? "var(--crit)"
                              : val >= thresholds.warning
                              ? "var(--warn)"
                              : "var(--accent)",
                        }}
                      />
                    </div>
                    <span className="core-val mono">{val}%</span>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>

        <div className="panel">
          <div className="panel-header">
            <div>
              <h2>Resource Trend</h2>
              <p className="panel-note">
                Hover for exact sample · Click legend to isolate series
              </p>
            </div>
            <button type="button" className="btn btn-ghost" onClick={() => onNavigate("telemetry")}>
              Full Analytics &rarr;
            </button>
          </div>
          <ResourceChart
            history={history}
            mode="resources"
            warn={thresholds.warning}
            crit={thresholds.critical}
            height={260}
          />
        </div>
      </section>

      {/* Recent State Transitions */}
      <section className="panel">
        <div className="panel-header">
          <div>
            <h2>Recent State Transitions &amp; Alerts</h2>
            <p className="panel-note">
              Real-time state changes captured by Nagios Core &amp; WEBGUARD collector
            </p>
          </div>
          <button type="button" className="btn btn-ghost" onClick={() => onNavigate("incidents")}>
            All Incidents ({events.length}) &rarr;
          </button>
        </div>

        {events.length === 0 ? (
          <p className="empty-text">
            No state transitions recorded yet. Run <code>simulate_failure.sh</code> on Ubuntu or trigger thresholds in Plugin Lab.
          </p>
        ) : (
          <div className="table-wrap">
            <table className="events-table">
              <thead>
                <tr>
                  <th>Time</th>
                  <th>Service</th>
                  <th>Transition</th>
                  <th>Source</th>
                  <th>Message</th>
                </tr>
              </thead>
              <tbody>
                {events.slice(0, 6).map((ev) => (
                  <tr key={ev.id}>
                    <td className="mono small">{formatTimestamp(ev.created_at)}</td>
                    <td><strong>{ev.service_name}</strong></td>
                    <td>
                      <span className={`pill ${statusClass(ev.previous_status)}`}>
                        {ev.previous_status || "INIT"}
                      </span>{" "}
                      &rarr;{" "}
                      <span className={`pill ${statusClass(ev.new_status)}`}>
                        {ev.new_status}
                      </span>
                    </td>
                    <td><span className="badge badge-neutral">{ev.source}</span></td>
                    <td className="msg-cell">{ev.message}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}
