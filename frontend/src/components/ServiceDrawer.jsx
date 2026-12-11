import React, { useState } from "react";
import { formatTimestamp, statusClass } from "../utils/format.js";
import { BellIcon, CheckCircleIcon, RefreshIcon, TerminalIcon, XIcon } from "./Icons.jsx";

export default function ServiceDrawer({
  service,
  nagiosAvailable,
  onClose,
  onNagiosAction,
  onOpenPluginLab,
  busyAction,
}) {
  const [ackComment, setAckComment] = useState("Investigating via WEBGUARD NOC");
  const [ackAuthor, setAckAuthor] = useState("noc-operator");

  if (!service) return null;

  const perfList = service.nagios_perfdata || [];
  const notificationsOn = service.nagios_notifications_enabled !== false;

  return (
    <div className="drawer-backdrop" onClick={onClose} role="presentation">
      <aside
        className="drawer-panel"
        onClick={(e) => e.stopPropagation()}
        aria-label={`${service.name} details`}
      >
        <div className="drawer-header">
          <div>
            <span className="service-category">{service.category}</span>
            <h2>{service.name}</h2>
          </div>
          <button type="button" className="icon-btn" onClick={onClose} aria-label="Close drawer">
            <XIcon size={18} />
          </button>
        </div>

        <div className="drawer-status-strip">
          <span className={`pill pill-lg ${statusClass(service.status)}`}>{service.status}</span>
          <span className="drawer-metric mono">{service.metric_value}</span>
          {service.acknowledged && <span className="badge badge-info">ACKNOWLEDGED</span>}
          {service.nagios_is_flapping && <span className="badge badge-warn">FLAPPING</span>}
          {service.nagios_state_type && (
            <span className="badge badge-neutral">{service.nagios_state_type}</span>
          )}
        </div>

        <div className="drawer-section">
          <h3>Live Probe Output</h3>
          <div className="detail-box">
            <div className="detail-row">
              <span>Probe State</span>
              <span className={`pill ${statusClass(service.live_status)}`}>{service.live_status}</span>
            </div>
            <p className="detail-output mono">{service.live_message}</p>
          </div>
        </div>

        <div className="drawer-section">
          <h3>Nagios Core 4.x Telemetry</h3>
          <div className="detail-box">
            <div className="detail-grid">
              <div>
                <span className="meta-lbl">Nagios State</span>
                <div>
                  {service.nagios_status ? (
                    <span className={`pill ${statusClass(service.nagios_status)}`}>
                      {service.nagios_status}
                    </span>
                  ) : (
                    <span className="muted">Not detected</span>
                  )}
                </div>
              </div>
              <div>
                <span className="meta-lbl">Attempt / Type</span>
                <div className="mono">
                  {service.nagios_attempt || "—"} {service.nagios_state_type ? `(${service.nagios_state_type})` : ""}
                </div>
              </div>
              <div>
                <span className="meta-lbl">Check Latency</span>
                <div className="mono">
                  {service.nagios_latency_ms !== null && service.nagios_latency_ms !== undefined
                    ? `${service.nagios_latency_ms} ms`
                    : "—"}
                </div>
              </div>
              <div>
                <span className="meta-lbl">Exec Time</span>
                <div className="mono">
                  {service.nagios_exec_time_s !== null && service.nagios_exec_time_s !== undefined
                    ? `${service.nagios_exec_time_s}s`
                    : "—"}
                </div>
              </div>
              <div>
                <span className="meta-lbl">Last Check</span>
                <div className="mono small">{formatTimestamp(service.nagios_last_check)}</div>
              </div>
              <div>
                <span className="meta-lbl">Next Check</span>
                <div className="mono small">{formatTimestamp(service.nagios_next_check)}</div>
              </div>
            </div>
            <p className="detail-output mono">
              {service.nagios_output ||
                (nagiosAvailable
                  ? "No Nagios plugin output recorded yet."
                  : "Nagios status.dat is active when deployed on Ubuntu.")}
            </p>
          </div>
        </div>

        {perfList.length > 0 && (
          <div className="drawer-section">
            <h3>Parsed Performance Data</h3>
            <div className="perf-grid">
              {perfList.map((p) => (
                <div key={p.label} className="perf-card">
                  <span className="meta-lbl">{p.label}</span>
                  <strong className="mono">
                    {p.value}
                    {p.uom}
                  </strong>
                  <span className="perf-bounds mono">
                    W: {p.warn ?? "—"} · C: {p.crit ?? "—"}
                  </span>
                </div>
              ))}
            </div>
          </div>
        )}

        <div className="drawer-section">
          <h3>Operator Controls</h3>
          <div className="drawer-actions">
            <button
              type="button"
              className="btn btn-primary"
              disabled={busyAction}
              onClick={() => onNagiosAction({ action: "force_check", service_name: service.name })}
            >
              <RefreshIcon size={15} /> Force Nagios Check
            </button>

            <button
              type="button"
              className="btn btn-secondary"
              disabled={busyAction}
              onClick={() =>
                onNagiosAction({
                  action: "toggle_notifications",
                  service_name: service.name,
                  enabled: !notificationsOn,
                })
              }
            >
              <BellIcon size={15} /> {notificationsOn ? "Mute Alerts" : "Enable Alerts"}
            </button>

            {service.plugin_hint && (
              <button
                type="button"
                className="btn btn-secondary"
                onClick={() => onOpenPluginLab(service.plugin_hint)}
              >
                <TerminalIcon size={15} /> Test {service.plugin_hint}
              </button>
            )}
          </div>

          <div className="ack-box">
            <div className="ack-inputs">
              <input
                type="text"
                className="input"
                value={ackAuthor}
                onChange={(e) => setAckAuthor(e.target.value)}
                placeholder="Operator"
                aria-label="Operator name"
              />
              <input
                type="text"
                className="input"
                value={ackComment}
                onChange={(e) => setAckComment(e.target.value)}
                placeholder="Acknowledgement note..."
                aria-label="Acknowledgement comment"
              />
            </div>
            <div className="ack-buttons">
              <button
                type="button"
                className="btn btn-secondary"
                disabled={busyAction}
                onClick={() =>
                  onNagiosAction({
                    action: "acknowledge",
                    service_name: service.name,
                    author: ackAuthor,
                    comment: ackComment,
                    status_at_ack: service.status,
                  })
                }
              >
                <CheckCircleIcon size={15} /> Acknowledge
              </button>
              {service.acknowledged && (
                <button
                  type="button"
                  className="btn btn-ghost"
                  disabled={busyAction}
                  onClick={() => onNagiosAction({ action: "remove_ack", service_name: service.name })}
                >
                  Clear Ack
                </button>
              )}
            </div>
            {service.acknowledgement && (
              <p className="ack-meta">
                Acknowledged by <strong>{service.acknowledgement.acknowledged_by}</strong>:{" "}
                {service.acknowledgement.comment} ({formatTimestamp(service.acknowledgement.acknowledged_at)})
              </p>
            )}
          </div>
        </div>
      </aside>
    </div>
  );
}
