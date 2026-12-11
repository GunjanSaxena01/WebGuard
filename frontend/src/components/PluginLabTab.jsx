import React, { useEffect, useState } from "react";
import { API_BASE, statusClass } from "../utils/format.js";
import { PlayIcon, TerminalIcon } from "./Icons.jsx";

const PLUGIN_CATALOG = [
  {
    id: "check_resources.py",
    title: "check_resources.py",
    desc: "Evaluates live CPU, RAM, and Disk utilization via psutil against warning/critical thresholds.",
  },
  {
    id: "check_flask.py",
    title: "check_flask.py",
    desc: "Probes Flask /health JSON status and HTTP response latency in milliseconds.",
  },
  {
    id: "check_mysql.py",
    title: "check_mysql.py",
    desc: "Verifies PyMySQL connectivity, executes SELECT 1, checks active threads and query latency.",
  },
];

export default function PluginLabTab({ initialPlugin, onToast }) {
  const [selectedPlugin, setSelectedPlugin] = useState(initialPlugin || "check_resources.py");
  const [metric, setMetric] = useState("all");
  const [resWarn, setResWarn] = useState("75");
  const [resCrit, setResCrit] = useState("90");

  const [flaskUrl, setFlaskUrl] = useState("http://127.0.0.1:5000/health");
  const [flaskWarnMs, setFlaskWarnMs] = useState("1000");
  const [flaskCritMs, setFlaskCritMs] = useState("3000");

  const [mysqlWarnMs, setMysqlWarnMs] = useState("500");
  const [mysqlCritMs, setMysqlCritMs] = useState("1500");
  const [simulateMissingPw, setSimulateMissingPw] = useState(false);

  const [running, setRunning] = useState(false);
  const [result, setResult] = useState(null);

  useEffect(() => {
    if (initialPlugin && PLUGIN_CATALOG.some((p) => p.id === initialPlugin)) {
      setSelectedPlugin(initialPlugin);
    }
  }, [initialPlugin]);

  const executePlugin = async (overridePlugin, overrideParams) => {
    const pluginToRun = overridePlugin || selectedPlugin;
    let params = overrideParams;
    if (!params) {
      if (pluginToRun === "check_resources.py") {
        params = { metric, warning: Number(resWarn), critical: Number(resCrit) };
      } else if (pluginToRun === "check_flask.py") {
        params = { url: flaskUrl, warning_ms: Number(flaskWarnMs), critical_ms: Number(flaskCritMs), timeout: 3 };
      } else {
        params = {
          warning_ms: Number(mysqlWarnMs),
          critical_ms: Number(mysqlCritMs),
          timeout: 3,
          simulate_missing_password: simulateMissingPw,
        };
      }
    }

    setRunning(true);
    try {
      const res = await fetch(`${API_BASE}/api/plugins/run`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ plugin: pluginToRun, params }),
      });
      const json = await res.json();
      if (!res.ok) {
        throw new Error(json.error || `HTTP ${res.status}`);
      }
      setResult(json);
    } catch (err) {
      onToast?.(err.message || "Failed to execute Nagios plugin", "error");
    } finally {
      setRunning(false);
    }
  };

  const runPreset = (preset) => {
    if (preset === "ok") {
      setSelectedPlugin("check_resources.py");
      setMetric("ram");
      setResWarn("99");
      setResCrit("100");
      executePlugin("check_resources.py", { metric: "ram", warning: 99, critical: 100 });
    } else if (preset === "warning") {
      setSelectedPlugin("check_resources.py");
      setMetric("ram");
      setResWarn("0.1");
      setResCrit("100");
      executePlugin("check_resources.py", { metric: "ram", warning: 0.1, critical: 100 });
    } else if (preset === "critical") {
      setSelectedPlugin("check_flask.py");
      setFlaskUrl("http://127.0.0.1:59999/health");
      executePlugin("check_flask.py", {
        url: "http://127.0.0.1:59999/health",
        warning_ms: 1000,
        critical_ms: 3000,
        timeout: 1,
      });
    } else if (preset === "unknown") {
      setSelectedPlugin("check_mysql.py");
      setSimulateMissingPw(true);
      executePlugin("check_mysql.py", {
        warning_ms: 500,
        critical_ms: 1500,
        timeout: 2,
        simulate_missing_password: true,
      });
    }
  };

  return (
    <div className="tab-stack">
      {/* Quick 4-State Verification Bar */}
      <section className="panel">
        <div className="panel-header">
          <div>
            <h2>Nagios 4-State Plugin Verification Lab</h2>
            <span className="panel-note">
              Safely execute any of the 3 official WEBGUARD Python plugins and inspect real exit codes (0, 1, 2, 3) &amp; perfdata
            </span>
          </div>
        </div>

        <div className="preset-row">
          <span className="small muted">One-click exit-code verification:</span>
          <button type="button" className="btn btn-secondary btn-sm" disabled={running} onClick={() => runPreset("ok")}>
            <span className="pill status-ok">0</span> Test OK
          </button>
          <button type="button" className="btn btn-secondary btn-sm" disabled={running} onClick={() => runPreset("warning")}>
            <span className="pill status-warning">1</span> Test WARNING
          </button>
          <button type="button" className="btn btn-secondary btn-sm" disabled={running} onClick={() => runPreset("critical")}>
            <span className="pill status-critical">2</span> Test CRITICAL
          </button>
          <button type="button" className="btn btn-secondary btn-sm" disabled={running} onClick={() => runPreset("unknown")}>
            <span className="pill status-unknown">3</span> Test UNKNOWN
          </button>
        </div>
      </section>

      <section className="two-col">
        {/* Plugin Selector & Parameter Form */}
        <div className="panel">
          <div className="panel-header">
            <h2>Plugin Runner</h2>
          </div>

          <div className="plugin-tabs">
            {PLUGIN_CATALOG.map((p) => (
              <button
                key={p.id}
                type="button"
                className={`plugin-tab ${selectedPlugin === p.id ? "active" : ""}`}
                onClick={() => setSelectedPlugin(p.id)}
              >
                <TerminalIcon size={14} />
                <span className="mono">{p.title}</span>
              </button>
            ))}
          </div>

          <p className="small muted">
            {PLUGIN_CATALOG.find((p) => p.id === selectedPlugin)?.desc}
          </p>

          {selectedPlugin === "check_resources.py" && (
            <div className="form-grid">
              <label className="field">
                <span>Metric (--metric)</span>
                <select className="input" value={metric} onChange={(e) => setMetric(e.target.value)}>
                  <option value="all">all (CPU + RAM + Disk)</option>
                  <option value="cpu">cpu</option>
                  <option value="ram">ram</option>
                  <option value="disk">disk</option>
                </select>
              </label>
              <label className="field">
                <span>Warning % (-w)</span>
                <input className="input mono" type="number" step="0.1" value={resWarn} onChange={(e) => setResWarn(e.target.value)} />
              </label>
              <label className="field">
                <span>Critical % (-c)</span>
                <input className="input mono" type="number" step="0.1" value={resCrit} onChange={(e) => setResCrit(e.target.value)} />
              </label>
            </div>
          )}

          {selectedPlugin === "check_flask.py" && (
            <div className="form-grid">
              <label className="field field-full">
                <span>Local Health URL (--url)</span>
                <input className="input mono" type="text" value={flaskUrl} onChange={(e) => setFlaskUrl(e.target.value)} />
              </label>
              <label className="field">
                <span>Warning ms (-w)</span>
                <input className="input mono" type="number" value={flaskWarnMs} onChange={(e) => setFlaskWarnMs(e.target.value)} />
              </label>
              <label className="field">
                <span>Critical ms (-c)</span>
                <input className="input mono" type="number" value={flaskCritMs} onChange={(e) => setFlaskCritMs(e.target.value)} />
              </label>
            </div>
          )}

          {selectedPlugin === "check_mysql.py" && (
            <div className="form-grid">
              <label className="field">
                <span>Warning ms (-w)</span>
                <input className="input mono" type="number" value={mysqlWarnMs} onChange={(e) => setMysqlWarnMs(e.target.value)} />
              </label>
              <label className="field">
                <span>Critical ms (-c)</span>
                <input className="input mono" type="number" value={mysqlCritMs} onChange={(e) => setMysqlCritMs(e.target.value)} />
              </label>
              <label className="toggle-label field-full">
                <input
                  type="checkbox"
                  checked={simulateMissingPw}
                  onChange={(e) => setSimulateMissingPw(e.target.checked)}
                />
                Simulate unset DB_PASSWORD (--password &quot;&quot;) to trigger UNKNOWN (exit 3)
              </label>
            </div>
          )}

          <div className="form-actions">
            <button
              type="button"
              className="btn btn-primary"
              disabled={running}
              onClick={() => executePlugin()}
            >
              <PlayIcon size={15} /> {running ? "Executing..." : `Run ${selectedPlugin}`}
            </button>
          </div>
        </div>

        {/* Live Terminal Output */}
        <div className="panel">
          <div className="panel-header">
            <h2>Execution Result</h2>
            {result && (
              <span className="mono small muted">{result.duration_ms} ms</span>
            )}
          </div>

          {!result ? (
            <div className="terminal-empty">
              Select a plugin or click a verification preset to execute a live Nagios check.
            </div>
          ) : (
            <div className="terminal-result">
              <div className="terminal-status-bar">
                <span className={`pill pill-lg ${statusClass(result.state)}`}>
                  {result.state} (Exit {result.exit_code})
                </span>
                <span className="mono small muted">{result.plugin}</span>
              </div>

              <div className="terminal-screen mono">
                <div className="term-cmd">$ {result.command_preview}</div>
                <div className="term-out">{result.stdout || "(no stdout)"}</div>
                {result.stderr && <div className="term-err">{result.stderr}</div>}
              </div>

              {result.perfdata?.length > 0 && (
                <div className="perf-grid">
                  {result.perfdata.map((p) => (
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
              )}
            </div>
          )}
        </div>
      </section>
    </div>
  );
}
