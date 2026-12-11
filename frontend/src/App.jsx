import React, { useCallback, useEffect, useMemo, useState } from "react";
import {
  ActivityIcon,
  AlertTriangleIcon,
  ChartIcon,
  ExternalLinkIcon,
  LayersIcon,
  MenuIcon,
  RefreshIcon,
  ServerIcon,
  ShieldCheckIcon,
  TerminalIcon,
} from "./components/Icons.jsx";
import OverviewTab from "./components/OverviewTab.jsx";
import ServicesTab from "./components/ServicesTab.jsx";
import TelemetryTab from "./components/TelemetryTab.jsx";
import IncidentsTab from "./components/IncidentsTab.jsx";
import PluginLabTab from "./components/PluginLabTab.jsx";
import StackTab from "./components/StackTab.jsx";
import ServiceDrawer from "./components/ServiceDrawer.jsx";
import { API_BASE, formatTimestamp, statusClass } from "./utils/format.js";

const NAV_ITEMS = [
  { id: "overview", label: "NOC Overview", icon: ActivityIcon },
  { id: "services", label: "Services & Nagios", icon: ServerIcon },
  { id: "telemetry", label: "Telemetry & SLA", icon: ChartIcon },
  { id: "incidents", label: "Incidents & Alerts", icon: AlertTriangleIcon },
  { id: "plugins", label: "Plugin Lab (3)", icon: TerminalIcon },
  { id: "stack", label: "DevOps Stack (IaC)", icon: LayersIcon },
];

export default function App() {
  const [activeTab, setActiveTab] = useState("overview");
  const [serviceStatusFilter, setServiceStatusFilter] = useState("ALL");
  const [selectedPlugin, setSelectedPlugin] = useState("check_resources.py");
  const [selectedServiceName, setSelectedServiceName] = useState(null);
  const [sidebarOpen, setSidebarOpen] = useState(false);

  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [collecting, setCollecting] = useState(false);
  const [busyAction, setBusyAction] = useState(false);
  const [error, setError] = useState("");
  const [refreshSeconds, setRefreshSeconds] = useState(5);
  const [toast, setToast] = useState(null);

  const showToast = useCallback((message, tone = "ok") => {
    setToast({ id: Date.now(), message, tone });
  }, []);

  useEffect(() => {
    if (!toast) return undefined;
    const t = setTimeout(() => setToast(null), 4000);
    return () => clearTimeout(t);
  }, [toast]);

  const loadDashboard = useCallback(async () => {
    try {
      const res = await fetch(`${API_BASE}/api/dashboard`);
      if (!res.ok) {
        throw new Error(`Backend responded with HTTP ${res.status}`);
      }
      const json = await res.json();
      setData(json);
      setError("");
    } catch (err) {
      setError(err.message || "Unable to reach Flask monitoring API.");
    } finally {
      setLoading(false);
    }
  }, []);

  const collectNow = async () => {
    setCollecting(true);
    try {
      const res = await fetch(`${API_BASE}/api/collect`, { method: "POST" });
      if (!res.ok) {
        throw new Error(`Collect request failed with HTTP ${res.status}`);
      }
      const json = await res.json();
      setData(json);
      setError("");
      showToast("Snapshot collected and persisted", "ok");
    } catch (err) {
      setError(err.message || "Failed to trigger monitoring collection.");
      showToast(err.message || "Failed to collect snapshot", "error");
    } finally {
      setCollecting(false);
    }
  };

  const handleNagiosAction = async (payload) => {
    setBusyAction(true);
    try {
      const res = await fetch(`${API_BASE}/api/nagios/command`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      const json = await res.json();
      if (!res.ok) {
        throw new Error(json.error || `HTTP ${res.status}`);
      }
      const delivered = json.nagios_delivery?.delivered;
      if (delivered) {
        showToast(`Nagios command sent: ${payload.action}`, "ok");
      } else if (payload.action === "acknowledge" || payload.action === "remove_ack") {
        showToast(`Saved ${payload.action} in WEBGUARD (Nagios pipe standby)`, "ok");
      } else {
        showToast(json.nagios_delivery?.reason || "Nagios command queued (pipe unavailable on dev host)", "warn");
      }
      await loadDashboard();
    } catch (err) {
      showToast(err.message || "Nagios command failed", "error");
    } finally {
      setBusyAction(false);
    }
  };

  useEffect(() => {
    loadDashboard();
  }, [loadDashboard]);

  useEffect(() => {
    if (!refreshSeconds) return undefined;
    const timer = setInterval(loadDashboard, refreshSeconds * 1000);
    return () => clearInterval(timer);
  }, [refreshSeconds, loadDashboard]);

  const selectedService = useMemo(() => {
    if (!selectedServiceName || !data?.services) return null;
    return data.services.find((s) => s.name === selectedServiceName) || null;
  }, [selectedServiceName, data]);

  const resources = data?.resources || {};
  const summary = data?.summary || {};
  const nagios = data?.nagios || {};
  const nagiosUrl = nagios.web_url || "/nagios";
  const activeNav = NAV_ITEMS.find((n) => n.id === activeTab) || NAV_ITEMS[0];
  const alertCount = (summary.critical_count || 0) + (summary.warning_count || 0);

  return (
    <div className="noc-shell">
      {/* Mobile Sidebar Backdrop */}
      {sidebarOpen && (
        <div className="sidebar-backdrop" onClick={() => setSidebarOpen(false)} role="presentation" />
      )}

      {/* Left Sidebar Navigation */}
      <aside className={`noc-sidebar ${sidebarOpen ? "is-open" : ""}`}>
        <div className="sidebar-brand">
          <div className="brand-mark">
            <ShieldCheckIcon size={20} />
          </div>
          <div>
            <div className="brand-title">WEBGUARD</div>
            <div className="brand-sub">SRE / NOC Console</div>
          </div>
        </div>

        <nav className="sidebar-nav" aria-label="Primary Navigation">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            const isActive = activeTab === item.id;
            return (
              <button
                key={item.id}
                type="button"
                className={`nav-item ${isActive ? "is-active" : ""}`}
                onClick={() => {
                  setActiveTab(item.id);
                  setSidebarOpen(false);
                }}
              >
                <Icon size={17} />
                <span>{item.label}</span>
                {item.id === "incidents" && alertCount > 0 && (
                  <span className="nav-badge">{alertCount}</span>
                )}
              </button>
            );
          })}
        </nav>

        <div className="sidebar-footer">
          <div className="stack-mini-title">3-TOOL ARCHITECTURE</div>
          <div className="stack-mini-list">
            <span>Terraform · IaC</span>
            <span>Ansible · Automation</span>
            <span>Nagios Core 4.x · Engine</span>
          </div>
          <a className="btn btn-secondary btn-full" href={nagiosUrl} target="_blank" rel="noreferrer">
            <ExternalLinkIcon size={14} /> Open Nagios UI
          </a>
        </div>
      </aside>

      {/* Main Content Area */}
      <div className="noc-main">
        <header className="noc-topbar">
          <div className="topbar-left">
            <button
              type="button"
              className="icon-btn mobile-menu-btn"
              onClick={() => setSidebarOpen((v) => !v)}
              aria-label="Toggle navigation"
            >
              <MenuIcon size={18} />
            </button>
            <div>
              <div className="topbar-title-row">
                <h1>{activeNav.label}</h1>
                {data?.overall_status && (
                  <span className={`pill ${statusClass(data.overall_status)}`}>
                    {data.overall_status}
                  </span>
                )}
              </div>
              <div className="topbar-meta mono">
                {resources.hostname || "webguard-ubuntu"} · Updated {formatTimestamp(data?.timestamp)}
              </div>
            </div>
          </div>

          <div className="topbar-right">
            <div className="health-pills">
              <span className={`conn-pill ${error ? "is-down" : "is-up"}`}>
                <span className="dot" /> Flask
              </span>
              <span className={`conn-pill ${nagios.available ? "is-up" : "is-standby"}`}>
                <span className="dot" /> Nagios
              </span>
              <span className={`conn-pill ${data?.database?.connected ? "is-up" : "is-down"}`}>
                <span className="dot" /> MySQL
              </span>
            </div>

            <select
              className="input select-sm"
              aria-label="Auto-refresh interval"
              value={refreshSeconds}
              onChange={(e) => setRefreshSeconds(Number(e.target.value))}
            >
              <option value={0}>Refresh: Off</option>
              <option value={5}>Live: 5s</option>
              <option value={10}>Live: 10s</option>
              <option value={30}>Live: 30s</option>
            </select>

            <button
              type="button"
              className="btn btn-primary btn-sm"
              onClick={collectNow}
              disabled={collecting}
            >
              <RefreshIcon size={14} className={collecting ? "spin" : ""} />
              {collecting ? "Collecting..." : "Collect Now"}
            </button>
          </div>
        </header>

        <main className="noc-content">
          {error && (
            <div className="alert-banner">
              <strong>Backend Connection Error:</strong> {error}
            </div>
          )}

          {loading && !data ? (
            <div className="loading-card">Initializing live infrastructure telemetry...</div>
          ) : (
            <>
              {activeTab === "overview" && (
                <OverviewTab
                  data={data}
                  onSelectService={(svc) => setSelectedServiceName(svc.name)}
                  onNavigate={setActiveTab}
                  onFilterAndOpenServices={(st) => {
                    setServiceStatusFilter(st);
                    setActiveTab("services");
                  }}
                  onForceAllChecks={() => handleNagiosAction({ action: "force_all_checks" })}
                  busyAction={busyAction}
                />
              )}

              {activeTab === "services" && (
                <ServicesTab
                  data={data}
                  statusFilter={serviceStatusFilter}
                  onStatusFilterChange={setServiceStatusFilter}
                  onSelectService={(svc) => setSelectedServiceName(svc.name)}
                  onNagiosAction={handleNagiosAction}
                  onForceAllChecks={() => handleNagiosAction({ action: "force_all_checks" })}
                  busyAction={busyAction}
                />
              )}

              {activeTab === "telemetry" && <TelemetryTab data={data} onToast={showToast} />}

              {activeTab === "incidents" && (
                <IncidentsTab
                  data={data}
                  onNagiosAction={handleNagiosAction}
                  busyAction={busyAction}
                />
              )}

              {activeTab === "plugins" && (
                <PluginLabTab
                  selectedPlugin={selectedPlugin}
                  onSelectPlugin={setSelectedPlugin}
                  onToast={showToast}
                />
              )}

              {activeTab === "stack" && <StackTab onToast={showToast} />}
            </>
          )}
        </main>
      </div>

      {/* Service Deep-Dive Slide-Over Drawer */}
      <ServiceDrawer
        service={selectedService}
        nagiosAvailable={Boolean(nagios.available)}
        onClose={() => setSelectedServiceName(null)}
        onNagiosAction={handleNagiosAction}
        onOpenPluginLab={(pluginName) => {
          setSelectedServiceName(null);
          setSelectedPlugin(pluginName);
          setActiveTab("plugins");
        }}
        busyAction={busyAction}
      />

      {/* Toast Notification */}
      {toast && (
        <div className={`toast toast-${toast.tone}`} role="status">
          {toast.message}
        </div>
      )}
    </div>
  );
}
