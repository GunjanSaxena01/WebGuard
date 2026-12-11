import React, { useMemo, useState } from "react";
import { formatRelativeTime, formatTimestamp, statusClass } from "../utils/format.js";
import { CheckCircleIcon, ExternalLinkIcon, RefreshIcon } from "./Icons.jsx";

export default function ServicesTab({
  data,
  statusFilter,
  onStatusFilterChange,
  onSelectService,
  onNagiosAction,
  onForceAllChecks,
  busyAction,
}) {
  const [search, setSearch] = useState("");
  const services = data?.services || [];
  const nagios = data?.nagios || {};
  const program = nagios.program || {};

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    return services.filter((svc) => {
      if (statusFilter !== "ALL" && svc.status !== statusFilter) return false;
      if (!q) return true;
      return (
        (svc.name || "").toLowerCase().includes(q) ||
        (svc.category || "").toLowerCase().includes(q) ||
        (svc.live_message || "").toLowerCase().includes(q) ||
        (svc.nagios_output || "").toLowerCase().includes(q)
      );
    });
  }, [services, statusFilter, search]);

  return (
    <div className="tab-stack">
      {/* Nagios Daemon Status Strip */}
      <section className="panel compact-panel">
        <div className="panel-header" style={{ marginBottom: 0 }}>
          <div>
            <h2>Nagios Core 4.x Engine &amp; Service Checks</h2>
            <p className="panel-note">
              {nagios.available
                ? `Engine v${program.version || "4.x"} (PID ${program.nagios_pid || "—"}) · Active Checks: ${
                    program.active_service_checks_enabled ? "ON" : "OFF"
                  } · Notifications: ${program.enable_notifications ? "ON" : "OFF"} · Flap Detection: ${
                    program.enable_flap_detection ? "ON" : "OFF"
                  }`
                : nagios.reason || "Nagios status.dat not detected on this host"}
            </p>
          </div>
          <div className="topbar-actions">
            <button
              type="button"
              className="btn btn-primary btn-sm"
              disabled={busyAction}
              onClick={onForceAllChecks}
            >
              <RefreshIcon size={14} /> Force All Checks
            </button>
            <a
              className="btn btn-secondary btn-sm"
              href={nagios.web_url || "/nagios"}
              target="_blank"
              rel="noreferrer"
            >
              <ExternalLinkIcon size={14} /> Nagios Core UI
            </a>
          </div>
        </div>
      </section>

      {/* Filter & Search Bar */}
      <section className="panel">
        <div className="toolbar">
          <div className="filter-pills">
            {["ALL", "OK", "WARNING", "CRITICAL", "UNKNOWN"].map((st) => (
              <button
                key={st}
                type="button"
                className={`filter-pill ${statusFilter === st ? "is-active" : ""}`}
                onClick={() => onStatusFilterChange(st)}
              >
                {st}
              </button>
            ))}
          </div>
          <input
            type="search"
            className="input search-input"
            placeholder="Filter services, categories, or plugin output..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
        </div>

        <div className="table-wrap">
          <table className="events-table">
            <thead>
              <tr>
                <th>Service / Target</th>
                <th>Effective</th>
                <th>Live Probe</th>
                <th>Nagios State</th>
                <th>Attempt / Latency</th>
                <th>Last Check</th>
                <th>Actions</th>
              </tr>
            </thead>
            <tbody>
              {filtered.map((svc) => (
                <tr key={svc.name}>
                  <td>
                    <button
                      type="button"
                      className="link-btn"
                      onClick={() => onSelectService(svc)}
                    >
                      <strong>{svc.name}</strong>
                    </button>
                    <div className="meta-lbl">
                      {svc.category}
                      {svc.acknowledged && <span className="badge badge-info" style={{ marginLeft: 6 }}>ACK</span>}
                      {svc.nagios_is_flapping && <span className="badge badge-warn" style={{ marginLeft: 6 }}>FLAP</span>}
                    </div>
                  </td>
                  <td>
                    <span className={`pill ${statusClass(svc.status)}`}>{svc.status}</span>
                    <div className="mono small" style={{ marginTop: 4 }}>{svc.metric_value}</div>
                  </td>
                  <td>
                    <span className={`pill ${statusClass(svc.live_status)}`}>{svc.live_status}</span>
                    <div className="small muted msg-truncate" title={svc.live_message}>
                      {svc.live_message}
                    </div>
                  </td>
                  <td>
                    {svc.nagios_status ? (
                      <>
                        <span className={`pill ${statusClass(svc.nagios_status)}`}>{svc.nagios_status}</span>
                        <div className="small muted msg-truncate" title={svc.nagios_output || ""}>
                          {svc.nagios_output}
                        </div>
                      </>
                    ) : (
                      <span className="muted small">Standby</span>
                    )}
                  </td>
                  <td className="mono small">
                    <div>{svc.nagios_attempt || "—"} {svc.nagios_state_type || ""}</div>
                    <div className="muted">
                      {svc.nagios_latency_ms !== null && svc.nagios_latency_ms !== undefined
                        ? `${svc.nagios_latency_ms}ms / ${svc.nagios_exec_time_s ?? 0}s`
                        : "—"}
                    </div>
                  </td>
                  <td className="mono small" title={formatTimestamp(svc.nagios_last_check)}>
                    {svc.nagios_last_check ? formatRelativeTime(svc.nagios_last_check) : "—"}
                  </td>
                  <td>
                    <div className="row-actions">
                      <button
                        type="button"
                        className="btn-xs"
                        disabled={busyAction}
                        title="Schedule immediate Nagios check"
                        onClick={() => onNagiosAction({ action: "force_check", service_name: svc.name })}
                      >
                        <RefreshIcon size={13} /> Check
                      </button>
                      <button
                        type="button"
                        className="btn-xs"
                        disabled={busyAction}
                        title="Inspect or acknowledge"
                        onClick={() => onSelectService(svc)}
                      >
                        <CheckCircleIcon size={13} /> Inspect
                      </button>
                    </div>
                  </td>
                </tr>
              ))}
              {filtered.length === 0 && (
                <tr>
                  <td colSpan={7} className="empty-text" style={{ textAlign: "center", padding: 24 }}>
                    No services match the current filter.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}
