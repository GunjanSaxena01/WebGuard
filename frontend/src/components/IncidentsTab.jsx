import React, { useMemo, useState } from "react";
import { formatTimestamp, statusClass } from "../utils/format.js";
import { CheckCircleIcon } from "./Icons.jsx";

export default function IncidentsTab({ data, onNagiosAction, busyAction }) {
  const [severityFilter, setSeverityFilter] = useState("ALL");
  const [search, setSearch] = useState("");

  const events = data?.events || [];
  const services = data?.services || [];

  const activeAcks = useMemo(
    () => services.filter((svc) => svc.acknowledged),
    [services]
  );

  const filteredEvents = useMemo(() => {
    const q = search.trim().toLowerCase();
    return events.filter((ev) => {
      if (severityFilter !== "ALL" && ev.new_status !== severityFilter) return false;
      if (!q) return true;
      return (
        (ev.service_name || "").toLowerCase().includes(q) ||
        (ev.message || "").toLowerCase().includes(q) ||
        (ev.source || "").toLowerCase().includes(q)
      );
    });
  }, [events, severityFilter, search]);

  return (
    <div className="tab-stack">
      {/* Active Acknowledgements */}
      <section className="panel">
        <div className="panel-header">
          <div>
            <h2>Active Incident Acknowledgements ({activeAcks.length})</h2>
            <p className="panel-note">
              Synced with MySQL <code>service_acknowledgements</code> &amp; Nagios Core <code>nagios.cmd</code>
            </p>
          </div>
        </div>

        {activeAcks.length === 0 ? (
          <p className="empty-text">No active acknowledgements. Click Acknowledge on any degraded service to track response.</p>
        ) : (
          <div className="ack-cards">
            {activeAcks.map((svc) => (
              <div key={svc.name} className="ack-card">
                <div className="ack-card-top">
                  <div>
                    <strong>{svc.name}</strong>
                    <span className={`pill ${statusClass(svc.status)}`} style={{ marginLeft: 8 }}>
                      {svc.status}
                    </span>
                  </div>
                  <button
                    type="button"
                    className="btn-xs"
                    disabled={busyAction}
                    onClick={() => onNagiosAction({ action: "remove_ack", service_name: svc.name })}
                  >
                    Clear Ack
                  </button>
                </div>
                {svc.acknowledgement ? (
                  <p className="ack-meta">
                    By <strong>{svc.acknowledgement.acknowledged_by}</strong>: {svc.acknowledgement.comment}{" "}
                    <span className="mono">({formatTimestamp(svc.acknowledgement.acknowledged_at)})</span>
                  </p>
                ) : (
                  <p className="ack-meta">Acknowledged in Nagios Core</p>
                )}
              </div>
            ))}
          </div>
        )}
      </section>

      {/* State Transition Audit Log */}
      <section className="panel">
        <div className="panel-header">
          <div>
            <h2>State Transition Audit Log ({filteredEvents.length})</h2>
            <p className="panel-note">
              Tracks OK &rarr; WARNING / CRITICAL / UNKNOWN &rarr; OK recovery events
            </p>
          </div>
        </div>

        <div className="toolbar">
          <div className="filter-pills">
            {["ALL", "CRITICAL", "WARNING", "UNKNOWN", "OK"].map((st) => (
              <button
                key={st}
                type="button"
                className={`filter-pill ${severityFilter === st ? "is-active" : ""}`}
                onClick={() => setSeverityFilter(st)}
              >
                {st}
              </button>
            ))}
          </div>
          <input
            type="search"
            className="input search-input"
            placeholder="Search service or alert message..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
        </div>

        {filteredEvents.length === 0 ? (
          <p className="empty-text">
            No matching state-transition alerts found.
          </p>
        ) : (
          <div className="table-wrap">
            <table className="events-table">
              <thead>
                <tr>
                  <th>Timestamp</th>
                  <th>Service</th>
                  <th>Transition</th>
                  <th>Source</th>
                  <th>Diagnostic Output</th>
                  <th>Action</th>
                </tr>
              </thead>
              <tbody>
                {filteredEvents.map((ev) => (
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
                    <td>
                      <button
                        type="button"
                        className="btn-xs"
                        disabled={busyAction}
                        onClick={() =>
                          onNagiosAction({
                            action: "acknowledge",
                            service_name: ev.service_name,
                            comment: `Ack alert #${ev.id}: ${ev.new_status}`,
                            status_at_ack: ev.new_status,
                          })
                        }
                      >
                        <CheckCircleIcon size={13} /> Ack
                      </button>
                    </td>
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
