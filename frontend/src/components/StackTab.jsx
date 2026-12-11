import React, { useEffect, useState } from "react";
import { API_BASE, statusClass } from "../utils/format.js";
import { CopyIcon, LayersIcon, ServerIcon, ShieldCheckIcon } from "./Icons.jsx";

const RUNBOOK_COMMANDS = [
  { label: "Validate Nagios Config", cmd: "sudo /usr/local/nagios/bin/nagios -v /usr/local/nagios/etc/nagios.cfg" },
  { label: "Verify All 4 Plugin Exit Codes", cmd: "bash /opt/webguard/scripts/test_plugins.sh" },
  { label: "Simulate Flask CRITICAL (Exit 2)", cmd: "sudo bash /opt/webguard/scripts/simulate_failure.sh flask" },
  { label: "Simulate RAM WARNING (Exit 1)", cmd: "sudo bash /opt/webguard/scripts/simulate_failure.sh warning" },
  { label: "Simulate MySQL UNKNOWN (Exit 3)", cmd: "sudo bash /opt/webguard/scripts/simulate_failure.sh unknown" },
  { label: "Recover All Services to OK (Exit 0)", cmd: "sudo bash /opt/webguard/scripts/recover_services.sh" },
];

export default function StackTab({ onToast }) {
  const [stack, setStack] = useState(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let mounted = true;
    fetch(`${API_BASE}/api/stack`)
      .then((r) => r.json())
      .then((json) => {
        if (mounted) setStack(json);
      })
      .catch(() => {})
      .finally(() => {
        if (mounted) setLoading(false);
      });
    return () => {
      mounted = false;
    };
  }, []);

  const copyCommand = async (cmd) => {
    try {
      await navigator.clipboard.writeText(cmd);
      onToast("Copied command to clipboard", "ok");
    } catch {
      onToast("Copy failed — select text manually", "warn");
    }
  };

  if (loading && !stack) {
    return <div className="loading-card">Inspecting Terraform, Ansible, and Nagios Core topology...</div>;
  }

  const tf = stack?.terraform || {};
  const ans = stack?.ansible || {};
  const nag = stack?.nagios || {};
  const units = stack?.systemd_services || [];

  return (
    <div className="tab-stack">
      {/* 3-Tool Architecture Banner */}
      <section className="panel compact-panel">
        <div className="panel-header" style={{ marginBottom: 0 }}>
          <div>
            <h2>WEBGUARD 3-Tool DevOps Pipeline</h2>
            <p className="panel-note">
              Strict infrastructure stack: <strong>Terraform</strong> (Provisioning) &rarr;{" "}
              <strong>Ansible</strong> (Automation &amp; Config) &rarr;{" "}
              <strong>Nagios Core 4.x</strong> (Monitoring &amp; 3 Custom Python Plugins)
            </p>
          </div>
          <div className="tool-pills">
            <span className="badge badge-info">1. Terraform</span>
            <span className="badge badge-info">2. Ansible</span>
            <span className="badge badge-info">3. Nagios Core 4.x</span>
          </div>
        </div>
      </section>

      {/* Systemd Services Row */}
      <section className="kpi-grid">
        {units.map((u) => (
          <div key={u.unit} className="kpi-card">
            <div className="kpi-head">
              <span className="kpi-label">{u.label}</span>
              <ServerIcon size={15} className="kpi-icon" />
            </div>
            <div>
              <span className={`pill ${statusClass(u.state === "active" ? "OK" : u.state === "failed" ? "CRITICAL" : "UNKNOWN")}`}>
                {u.state.toUpperCase()}
              </span>
            </div>
            <span className="kpi-meta mono">{u.detail}</span>
          </div>
        ))}
      </section>

      {/* Terraform + Ansible */}
      <section className="two-col">
        <div className="panel">
          <div className="panel-header">
            <div>
              <h2>1. Terraform (Infrastructure Provisioning)</h2>
              <p className="panel-note">Generates Ansible inventory and non-secret group variables</p>
            </div>
            <span className={`pill ${tf.state_present ? "status-ok" : "status-warning"}`}>
              {tf.state_present ? "STATE APPLIED" : "NO STATE"}
            </span>
          </div>

          <h3 className="subhead">Managed Resources</h3>
          <div className="kv-list">
            {(tf.resources || []).length === 0 ? (
              <p className="muted small">Run <code>terraform apply</code> to generate state.</p>
            ) : (
              tf.resources.map((res, idx) => (
                <div key={idx} className="kv-row">
                  <span className="mono">{res.type}.{res.name}</span>
                  <span className="badge badge-neutral">{res.mode}</span>
                </div>
              ))
            )}
          </div>

          <h3 className="subhead" style={{ marginTop: 14 }}>Terraform Outputs</h3>
          <div className="kv-list">
            {Object.entries(tf.outputs || {}).map(([k, v]) => (
              <div key={k} className="kv-row">
                <span className="meta-lbl">{k}</span>
                <span className="mono small">{String(v)}</span>
              </div>
            ))}
          </div>
        </div>

        <div className="panel">
          <div className="panel-header">
            <div>
              <h2>2. Ansible (Configuration Management)</h2>
              <p className="panel-note">Automated deployment of Apache, MySQL, Flask, React &amp; Nagios Core</p>
            </div>
            <span className={`pill ${ans.inventory_present ? "status-ok" : "status-warning"}`}>
              {ans.inventory_present ? "INVENTORY READY" : "MISSING"}
            </span>
          </div>

          <h3 className="subhead">Playbook Execution Stages</h3>
          <ol className="stage-list">
            {(ans.playbook_stages || []).map((st, idx) => (
              <li key={idx}>
                <LayersIcon size={14} /> <span>{st}</span>
              </li>
            ))}
          </ol>

          <h3 className="subhead" style={{ marginTop: 14 }}>Inventory &amp; Non-Secret Variables</h3>
          <div className="kv-list">
            {(ans.inventory_hosts || []).map((h, i) => (
              <div key={i} className="kv-row">
                <span className="meta-lbl">hosts.ini</span>
                <span className="mono small">{h}</span>
              </div>
            ))}
            {Object.entries(ans.group_vars || {}).map(([k, v]) => (
              <div key={k} className="kv-row">
                <span className="meta-lbl">{k}</span>
                <span className="mono small">{v}</span>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* Nagios Object Configs & Runbook */}
      <section className="two-col">
        <div className="panel">
          <div className="panel-header">
            <div>
              <h2>3. Nagios Core 4.x Object Configs</h2>
              <p className="panel-note">Parsed from <code>webguard-host.cfg</code> &amp; <code>webguard-commands.cfg</code></p>
            </div>
            <ShieldCheckIcon size={18} className="kpi-icon" />
          </div>

          <div className="table-wrap">
            <table className="events-table">
              <thead>
                <tr>
                  <th>Object</th>
                  <th>Check Command</th>
                  <th>Interval</th>
                  <th>Attempts</th>
                </tr>
              </thead>
              <tbody>
                {(nag.objects || []).map((obj, idx) => (
                  <tr key={idx}>
                    <td>
                      <strong>{obj.service_description || obj.host_name}</strong>
                      <div className="meta-lbl">{obj.object_type}</div>
                    </td>
                    <td className="mono small">{obj.check_command}</td>
                    <td className="mono small">{obj.check_interval || "1"}m</td>
                    <td className="mono small">{obj.max_check_attempts || "2"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>

        <div className="panel">
          <div className="panel-header">
            <div>
              <h2>SRE Failure Simulation &amp; Recovery Runbook</h2>
              <p className="panel-note">Copyable Ubuntu host CLI commands to demonstrate live Nagios transitions</p>
            </div>
          </div>

          <div className="runbook-list">
            {RUNBOOK_COMMANDS.map((item) => (
              <div key={item.label} className="runbook-item">
                <div className="runbook-head">
                  <span>{item.label}</span>
                  <button
                    type="button"
                    className="btn-xs"
                    onClick={() => copyCommand(item.cmd)}
                    title="Copy command"
                  >
                    <CopyIcon size={13} /> Copy
                  </button>
                </div>
                <code className="runbook-cmd mono">{item.cmd}</code>
              </div>
            ))}
          </div>
        </div>
      </section>
    </div>
  );
}
