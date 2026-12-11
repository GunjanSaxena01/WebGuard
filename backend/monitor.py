"""Real-time infrastructure monitoring collector, plugin runner, and stack inspector for WEBGUARD."""

from datetime import datetime, timezone
import json
import os
import platform
import re
import subprocess
import sys
import threading
import time
from typing import Any

import psutil
import requests

from config import Config
from db import (
    check_mysql_health,
    compute_sla_from_items,
    delete_acknowledgement,
    ensure_tables,
    fetch_acknowledgements,
    fetch_events,
    fetch_history,
    record_event,
    record_snapshot,
    upsert_acknowledgement,
)
from nagios_parser import (
    build_nagios_command,
    parse_performance_data,
    parse_status_dat,
    send_nagios_command,
)

STATUS_SEVERITY = {
    "OK": 0,
    "UNKNOWN": 1,
    "WARNING": 2,
    "CRITICAL": 3,
}

EXIT_CODE_STATE = {
    0: "OK",
    1: "WARNING",
    2: "CRITICAL",
    3: "UNKNOWN",
}

ALLOWED_PLUGINS = ("check_flask.py", "check_mysql.py", "check_resources.py")

_state_lock = threading.Lock()
_last_service_states: dict[str, str] = {}
_recent_local_history: list[dict[str, Any]] = []
_recent_local_events: list[dict[str, Any]] = []
_local_acknowledgements: dict[str, dict[str, Any]] = {}
_prev_net_sample: dict[str, Any] | None = None
_collector_started = False


def _disk_path() -> str:
    if os.name == "nt":
        return os.getenv("SystemDrive", "C:") + "\\"
    return "/"


def _threshold_status(value: float, warn: float, crit: float) -> str:
    if value >= crit:
        return "CRITICAL"
    if value >= warn:
        return "WARNING"
    return "OK"


def _worst_status(statuses: list[str]) -> str:
    if not statuses:
        return "UNKNOWN"
    return max(statuses, key=lambda s: STATUS_SEVERITY.get(s, 1))


def check_apache_health() -> dict[str, Any]:
    """Probe the Apache HTTP server endpoint."""
    url = Config.APACHE_CHECK_URL
    start = time.perf_counter()
    try:
        resp = requests.get(url, timeout=3)
        elapsed_ms = round((time.perf_counter() - start) * 1000.0, 2)
        if resp.status_code >= 500 or elapsed_ms >= 5000.0:
            return {
                "status": "CRITICAL",
                "response_ms": elapsed_ms,
                "status_code": resp.status_code,
                "message": f"Apache HTTP {resp.status_code} in {elapsed_ms}ms",
            }
        if resp.status_code >= 400 or elapsed_ms >= 2000.0:
            return {
                "status": "WARNING",
                "response_ms": elapsed_ms,
                "status_code": resp.status_code,
                "message": f"Apache HTTP {resp.status_code} in {elapsed_ms}ms",
            }
        return {
            "status": "OK",
            "response_ms": elapsed_ms,
            "status_code": resp.status_code,
            "message": f"HTTP {resp.status_code} from {url} in {elapsed_ms}ms",
        }
    except requests.exceptions.RequestException as exc:
        return {
            "status": "CRITICAL",
            "response_ms": None,
            "status_code": None,
            "message": f"Apache unreachable at {url}: {exc}",
        }


def check_flask_internal_health() -> dict[str, Any]:
    """Measure live Flask process telemetry (RSS, threads, uptime, check latency)."""
    start = time.perf_counter()
    proc = psutil.Process(os.getpid())
    mem_mb = round(proc.memory_info().rss / (1024 ** 2), 1)
    threads = proc.num_threads()
    uptime_s = int(max(0, time.time() - Config.APP_START_TIME))
    elapsed_ms = round((time.perf_counter() - start) * 1000.0, 2)
    return {
        "status": "OK",
        "response_ms": elapsed_ms,
        "memory_mb": mem_mb,
        "threads": threads,
        "uptime_seconds": uptime_s,
        "message": f"Flask API active on port {Config.FLASK_PORT} ({mem_mb} MB RSS, {threads} threads, {elapsed_ms}ms)",
    }


def collect_system_resources() -> dict[str, Any]:
    """Collect real CPU, RAM, Swap, Disk, Network I/O, and host uptime metrics via psutil."""
    global _prev_net_sample

    cpu_pct = round(float(psutil.cpu_percent(interval=0.2)), 1)
    try:
        per_core = [round(float(x), 1) for x in psutil.cpu_percent(interval=None, percpu=True)]
    except Exception:
        per_core = []

    cpu_freq_mhz = None
    try:
        freq = psutil.cpu_freq()
        if freq and freq.current:
            cpu_freq_mhz = round(float(freq.current), 0)
    except Exception:
        pass

    ram = psutil.virtual_memory()
    ram_pct = round(float(ram.percent), 1)

    try:
        swap = psutil.swap_memory()
        swap_pct = round(float(swap.percent), 1)
        swap_used_gb = round(swap.used / (1024 ** 3), 2)
        swap_total_gb = round(swap.total / (1024 ** 3), 2)
    except Exception:
        swap_pct = 0.0
        swap_used_gb = 0.0
        swap_total_gb = 0.0

    disk_root = _disk_path()
    disk = psutil.disk_usage(disk_root)
    disk_pct = round(float(disk.percent), 1)

    disk_read_mb = None
    disk_write_mb = None
    try:
        dio = psutil.disk_io_counters()
        if dio:
            disk_read_mb = round(dio.read_bytes / (1024 ** 2), 1)
            disk_write_mb = round(dio.write_bytes / (1024 ** 2), 1)
    except Exception:
        pass

    net_sent_mb = 0.0
    net_recv_mb = 0.0
    net_packets_sent = 0
    net_packets_recv = 0
    net_err_in = 0
    net_err_out = 0
    net_tx_kbps = 0.0
    net_rx_kbps = 0.0
    try:
        nio = psutil.net_io_counters()
        if nio:
            now_ts = time.monotonic()
            net_sent_mb = round(nio.bytes_sent / (1024 ** 2), 2)
            net_recv_mb = round(nio.bytes_recv / (1024 ** 2), 2)
            net_packets_sent = int(nio.packets_sent)
            net_packets_recv = int(nio.packets_recv)
            net_err_in = int(nio.errin)
            net_err_out = int(nio.errout)

            with _state_lock:
                if _prev_net_sample is not None:
                    dt = max(0.2, now_ts - _prev_net_sample["ts"])
                    d_sent = max(0, nio.bytes_sent - _prev_net_sample["sent"])
                    d_recv = max(0, nio.bytes_recv - _prev_net_sample["recv"])
                    net_tx_kbps = round((d_sent / 1024.0) / dt, 1)
                    net_rx_kbps = round((d_recv / 1024.0) / dt, 1)
                _prev_net_sample = {
                    "ts": now_ts,
                    "sent": nio.bytes_sent,
                    "recv": nio.bytes_recv,
                }
    except Exception:
        pass

    uptime_seconds = int(max(0, time.time() - psutil.boot_time()))
    load_avg = None
    if hasattr(os, "getloadavg"):
        try:
            load_avg = [round(x, 2) for x in os.getloadavg()]
        except OSError:
            load_avg = None

    try:
        process_count = len(psutil.pids())
    except Exception:
        process_count = None

    return {
        "hostname": platform.node(),
        "os": f"{platform.system()} {platform.release()}",
        "arch": platform.machine(),
        "python_version": platform.python_version(),
        "uptime_seconds": uptime_seconds,
        "load_avg": load_avg,
        "process_count": process_count,
        "cpu_percent": cpu_pct,
        "cpu_per_core": per_core,
        "cpu_cores": psutil.cpu_count(logical=True) or 1,
        "cpu_freq_mhz": cpu_freq_mhz,
        "ram_percent": ram_pct,
        "ram_used_gb": round(ram.used / (1024 ** 3), 2),
        "ram_available_gb": round(ram.available / (1024 ** 3), 2),
        "ram_total_gb": round(ram.total / (1024 ** 3), 2),
        "swap_percent": swap_pct,
        "swap_used_gb": swap_used_gb,
        "swap_total_gb": swap_total_gb,
        "disk_percent": disk_pct,
        "disk_used_gb": round(disk.used / (1024 ** 3), 2),
        "disk_free_gb": round(disk.free / (1024 ** 3), 2),
        "disk_total_gb": round(disk.total / (1024 ** 3), 2),
        "disk_path": disk_root,
        "disk_read_mb": disk_read_mb,
        "disk_write_mb": disk_write_mb,
        "net_sent_mb": net_sent_mb,
        "net_recv_mb": net_recv_mb,
        "net_tx_kbps": net_tx_kbps,
        "net_rx_kbps": net_rx_kbps,
        "net_packets_sent": net_packets_sent,
        "net_packets_recv": net_packets_recv,
        "net_err_in": net_err_in,
        "net_err_out": net_err_out,
    }


def _find_nagios_service(nagios_data: dict[str, Any], name: str) -> dict[str, Any] | None:
    if not nagios_data.get("available"):
        return None
    target = name.lower()
    for svc in nagios_data.get("services", []):
        if svc.get("service_description", "").lower() == target:
            return svc
    return None


def _merge_acknowledgements() -> dict[str, dict[str, Any]]:
    db_acks = fetch_acknowledgements()
    with _state_lock:
        merged = dict(_local_acknowledgements)
    merged.update(db_acks)
    return merged


def collect_monitoring_snapshot(persist: bool = False) -> dict[str, Any]:
    """Collect live infrastructure checks and Nagios Core status."""
    now_iso = datetime.now(timezone.utc).isoformat()
    resources = collect_system_resources()
    apache = check_apache_health()
    flask_health = check_flask_internal_health()
    mysql = check_mysql_health()
    nagios = parse_status_dat(Config.NAGIOS_STATUS_FILE)
    acks = _merge_acknowledgements()

    warn = Config.RESOURCE_WARN_THRESHOLD
    crit = Config.RESOURCE_CRIT_THRESHOLD

    cpu_status = _threshold_status(resources["cpu_percent"], warn, crit)
    ram_status = _threshold_status(resources["ram_percent"], warn, crit)
    disk_status = _threshold_status(resources["disk_percent"], warn, crit)

    nagios_host = nagios["hosts"][0] if nagios.get("available") and nagios.get("hosts") else None

    services: list[dict[str, Any]] = []

    def add_service(
        name: str,
        category: str,
        live_status: str,
        live_message: str,
        metric_value: str,
        nagios_svc_name: str | None = None,
        is_host: bool = False,
        plugin_hint: str | None = None,
    ) -> None:
        nagios_entry = nagios_host if is_host else _find_nagios_service(nagios, nagios_svc_name or name)
        nagios_status = nagios_entry["status"] if nagios_entry else None
        nagios_output = nagios_entry["plugin_output"] if nagios_entry else None
        nagios_last_check = nagios_entry["last_check"] if nagios_entry else None

        effective_status = live_status
        if nagios_status and STATUS_SEVERITY.get(nagios_status, 0) > STATUS_SEVERITY.get(live_status, 0):
            effective_status = nagios_status

        local_ack = acks.get(name)
        is_acked = bool(
            (nagios_entry and nagios_entry.get("acknowledged"))
            or local_ack is not None
        )

        services.append({
            "name": name,
            "category": category,
            "status": effective_status,
            "live_status": live_status,
            "live_message": live_message,
            "metric_value": metric_value,
            "plugin_hint": plugin_hint,
            "nagios_status": nagios_status,
            "nagios_output": nagios_output,
            "nagios_last_check": nagios_last_check,
            "nagios_next_check": nagios_entry.get("next_check") if nagios_entry else None,
            "nagios_last_state_change": nagios_entry.get("last_state_change") if nagios_entry else None,
            "nagios_state_type": nagios_entry.get("state_type") if nagios_entry else None,
            "nagios_attempt": (
                f"{nagios_entry.get('current_attempt')}/{nagios_entry.get('max_attempts')}"
                if nagios_entry and nagios_entry.get("current_attempt")
                else None
            ),
            "nagios_latency_ms": (
                round(nagios_entry["check_latency"] * 1000, 1)
                if nagios_entry and nagios_entry.get("check_latency") is not None
                else None
            ),
            "nagios_exec_time_s": nagios_entry.get("check_execution_time") if nagios_entry else None,
            "nagios_notifications_enabled": (
                nagios_entry.get("notifications_enabled") if nagios_entry else None
            ),
            "nagios_is_flapping": nagios_entry.get("is_flapping", False) if nagios_entry else False,
            "nagios_perfdata": nagios_entry.get("perfdata", []) if nagios_entry else [],
            "acknowledged": is_acked,
            "acknowledgement": local_ack,
        })

    add_service(
        name="Ubuntu Server Availability",
        category="Infrastructure",
        live_status="OK",
        live_message=f"Host {resources['hostname']} ({resources['os']}) online, uptime {resources['uptime_seconds']}s",
        metric_value=f"{resources['uptime_seconds'] // 3600}h {(resources['uptime_seconds'] % 3600) // 60}m",
        is_host=True,
    )
    add_service(
        name="Apache Web Server",
        category="Web Server",
        live_status=apache["status"],
        live_message=apache["message"],
        metric_value=f"{apache['response_ms']} ms" if apache["response_ms"] is not None else "Down",
        nagios_svc_name="Apache Web Server",
    )
    add_service(
        name="Flask Application Health",
        category="Backend API",
        live_status=flask_health["status"],
        live_message=flask_health["message"],
        metric_value=f"{flask_health['response_ms']} ms",
        nagios_svc_name="Flask Application Health",
        plugin_hint="check_flask.py",
    )
    add_service(
        name="MySQL Connectivity",
        category="Database",
        live_status=mysql["status"],
        live_message=mysql["message"],
        metric_value=f"{mysql['response_ms']} ms" if mysql["response_ms"] is not None else "Disconnected",
        nagios_svc_name="MySQL Connectivity",
        plugin_hint="check_mysql.py",
    )
    add_service(
        name="CPU Usage",
        category="System Resource",
        live_status=cpu_status,
        live_message=f"CPU utilization {resources['cpu_percent']}% ({resources['cpu_cores']} cores)",
        metric_value=f"{resources['cpu_percent']}%",
        nagios_svc_name="CPU Usage",
        plugin_hint="check_resources.py",
    )
    add_service(
        name="RAM Usage",
        category="System Resource",
        live_status=ram_status,
        live_message=f"Memory {resources['ram_used_gb']} / {resources['ram_total_gb']} GB ({resources['ram_percent']}%)",
        metric_value=f"{resources['ram_percent']}%",
        nagios_svc_name="RAM Usage",
        plugin_hint="check_resources.py",
    )
    add_service(
        name="Disk Usage",
        category="System Resource",
        live_status=disk_status,
        live_message=f"Disk {resources['disk_used_gb']} / {resources['disk_total_gb']} GB on {resources['disk_path']} ({resources['disk_percent']}%)",
        metric_value=f"{resources['disk_percent']}%",
        nagios_svc_name="Disk Usage",
        plugin_hint="check_resources.py",
    )

    overall_status = _worst_status([svc["status"] for svc in services])
    summary = {
        "total_services": len(services),
        "ok_count": sum(1 for svc in services if svc["status"] == "OK"),
        "warning_count": sum(1 for svc in services if svc["status"] == "WARNING"),
        "critical_count": sum(1 for svc in services if svc["status"] == "CRITICAL"),
        "unknown_count": sum(1 for svc in services if svc["status"] == "UNKNOWN"),
        "acknowledged_count": sum(1 for svc in services if svc["acknowledged"]),
    }

    snapshot_row = {
        "cpu_percent": resources["cpu_percent"],
        "ram_percent": resources["ram_percent"],
        "disk_percent": resources["disk_percent"],
        "apache_status": apache["status"],
        "flask_status": flask_health["status"],
        "mysql_status": mysql["status"],
        "apache_response_ms": apache["response_ms"],
        "flask_response_ms": flask_health["response_ms"],
        "mysql_response_ms": mysql["response_ms"],
        "overall_status": overall_status,
        "recorded_at": now_iso,
    }

    if persist:
        _persist_snapshot_and_events(snapshot_row, services, now_iso)

    history_res = fetch_history(limit=60)
    events_res = fetch_events(limit=40)

    with _state_lock:
        local_hist = list(_recent_local_history)
        local_evts = list(_recent_local_events)

    history_items = history_res["items"] if history_res["available"] else local_hist
    event_items = events_res["items"] if events_res["available"] else local_evts
    sla = compute_sla_from_items(history_items, event_items)

    return {
        "timestamp": now_iso,
        "overall_status": overall_status,
        "summary": summary,
        "thresholds": {"warning": warn, "critical": crit},
        "resources": resources,
        "services": services,
        "sla": sla,
        "flask": {
            "uptime_seconds": flask_health["uptime_seconds"],
            "memory_mb": flask_health["memory_mb"],
            "threads": flask_health["threads"],
            "response_ms": flask_health["response_ms"],
        },
        "nagios": {
            "available": nagios.get("available", False),
            "web_url": Config.NAGIOS_WEB_URL,
            "status_file": Config.NAGIOS_STATUS_FILE,
            "cmd_file": Config.NAGIOS_CMD_FILE,
            "cmd_pipe_available": bool(Config.NAGIOS_CMD_FILE and os.path.exists(Config.NAGIOS_CMD_FILE)),
            "host_name": (nagios_host.get("host_name") if nagios_host else Config.NAGIOS_HOST_NAME),
            "reason": nagios.get("reason"),
            "program": nagios.get("program", {}),
            "hosts": nagios.get("hosts", []),
            "services": nagios.get("services", []),
        },
        "database": {
            "connected": mysql["connected"],
            "status": mysql["status"],
            "response_ms": mysql["response_ms"],
            "threads_connected": mysql["threads_connected"],
            "message": mysql["message"],
        },
        "history": history_items,
        "history_source": "mysql" if history_res["available"] else "memory_session",
        "events": event_items,
    }


def _persist_snapshot_and_events(
    snapshot_row: dict[str, Any],
    services: list[dict[str, Any]],
    now_iso: str,
) -> None:
    record_snapshot(snapshot_row)

    with _state_lock:
        _recent_local_history.append(snapshot_row)
        if len(_recent_local_history) > 60:
            del _recent_local_history[0]

        for svc in services:
            name = svc["name"]
            new_status = svc["status"]
            prev_status = _last_service_states.get(name)
            if prev_status is not None and prev_status != new_status:
                msg = svc["nagios_output"] or svc["live_message"]
                source = "nagios" if svc["nagios_status"] == new_status else "monitor"
                record_event(name, prev_status, new_status, msg, source=source)
                _recent_local_events.insert(0, {
                    "id": int(time.time() * 1000),
                    "service_name": name,
                    "previous_status": prev_status,
                    "new_status": new_status,
                    "message": msg,
                    "source": source,
                    "created_at": now_iso,
                })
                if len(_recent_local_events) > 40:
                    _recent_local_events.pop()
            _last_service_states[name] = new_status


def start_background_collector() -> None:
    """Start daemon thread to collect real metrics at a steady interval."""
    global _collector_started
    with _state_lock:
        if _collector_started:
            return
        _collector_started = True

    def _loop() -> None:
        ensure_tables()
        while True:
            try:
                collect_monitoring_snapshot(persist=True)
            except Exception:
                pass
            time.sleep(max(5, Config.COLLECTOR_INTERVAL_SECONDS))

    thread = threading.Thread(target=_loop, name="webguard-collector", daemon=True)
    thread.start()


def _resolve_plugin_path(plugin_name: str) -> str:
    nagios_libexec = os.path.join("/usr/local/nagios/libexec", plugin_name)
    if os.path.isfile(nagios_libexec):
        return nagios_libexec
    return os.path.join(Config.PROJECT_ROOT, "nagios", "plugins", plugin_name)


def run_custom_plugin(plugin_name: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
    """Safely execute one of the 3 allowlisted WEBGUARD Nagios Python plugins."""
    if plugin_name not in ALLOWED_PLUGINS:
        raise ValueError(f"Plugin '{plugin_name}' is not in the allowlisted WEBGUARD plugins: {ALLOWED_PLUGINS}")

    params = params or {}
    plugin_path = _resolve_plugin_path(plugin_name)
    if not os.path.isfile(plugin_path):
        raise FileNotFoundError(f"Plugin file not found: {plugin_path}")

    cmd: list[str] = [sys.executable, plugin_path]
    preview_parts: list[str] = ["python3", plugin_name]

    if plugin_name == "check_resources.py":
        metric = str(params.get("metric", "all")).lower()
        if metric not in ("all", "cpu", "ram", "disk"):
            raise ValueError("metric must be one of: all, cpu, ram, disk")
        warn = float(params.get("warning", Config.RESOURCE_WARN_THRESHOLD))
        crit = float(params.get("critical", Config.RESOURCE_CRIT_THRESHOLD))
        cmd.extend(["--metric", metric, "-w", str(warn), "-c", str(crit), "--cpu-interval", "0.2"])
        preview_parts.extend(["--metric", metric, "-w", str(warn), "-c", str(crit), "--cpu-interval", "0.2"])

    elif plugin_name == "check_flask.py":
        warn_ms = float(params.get("warning_ms", 1000.0))
        crit_ms = float(params.get("critical_ms", 3000.0))
        timeout_s = max(0.5, min(10.0, float(params.get("timeout", 3.0))))
        url = str(params.get("url") or Config.FLASK_HEALTH_URL).strip()
        if not (url.startswith("http://127.0.0.1") or url.startswith("http://localhost")):
            raise ValueError("URL must target local 127.0.0.1 or localhost for safety")
        cmd.extend(["--url", url, "-w", str(warn_ms), "-c", str(crit_ms), "-t", str(timeout_s)])
        preview_parts.extend(["--url", url, "-w", str(warn_ms), "-c", str(crit_ms), "-t", str(timeout_s)])

    elif plugin_name == "check_mysql.py":
        warn_ms = float(params.get("warning_ms", 500.0))
        crit_ms = float(params.get("critical_ms", 1500.0))
        timeout_s = max(1, min(10, int(params.get("timeout", 3))))
        simulate_missing_pw = bool(params.get("simulate_missing_password", False))
        cmd.extend(["-w", str(warn_ms), "-c", str(crit_ms), "-t", str(timeout_s)])
        preview_parts.extend(["-w", str(warn_ms), "-c", str(crit_ms), "-t", str(timeout_s)])
        if simulate_missing_pw:
            cmd.extend(["--password", ""])
            preview_parts.extend(["--password", '""'])

    start = time.perf_counter()
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=12, check=False)
    duration_ms = round((time.perf_counter() - start) * 1000.0, 2)

    raw_stdout = (proc.stdout or "").strip()
    raw_stderr = (proc.stderr or "").strip()
    summary_part, _, perf_part = raw_stdout.partition("|")
    parsed_perf = parse_performance_data(perf_part.strip()) if perf_part else []

    return {
        "plugin": plugin_name,
        "plugin_path": plugin_path,
        "exit_code": proc.returncode,
        "state": EXIT_CODE_STATE.get(proc.returncode, "UNKNOWN"),
        "stdout": raw_stdout,
        "stderr": raw_stderr,
        "summary_text": summary_part.strip(),
        "perfdata_raw": perf_part.strip(),
        "perfdata": parsed_perf,
        "duration_ms": duration_ms,
        "command_preview": " ".join(preview_parts),
        "executed_at": datetime.now(timezone.utc).isoformat(),
    }


def execute_nagios_action(
    action: str,
    service_name: str | None = None,
    author: str = "noc-operator",
    comment: str = "Acknowledged via WEBGUARD NOC",
    enabled: bool = True,
    status_at_ack: str = "WARNING",
) -> dict[str, Any]:
    """Execute a Nagios external command and persist local acknowledgement state."""
    cmd_line, err = build_nagios_command(
        action=action,
        host_name=Config.NAGIOS_HOST_NAME,
        service_name=service_name,
        author=author,
        comment=comment,
        enabled=enabled,
    )
    if err or not cmd_line:
        return {"ok": False, "error": err or "Invalid command"}

    delivery = send_nagios_command(Config.NAGIOS_CMD_FILE, cmd_line)

    # Also track acknowledgement state locally / in MySQL so UI reflects acks even without nagios.cmd
    if service_name and action == "acknowledge":
        ack_record = {
            "service_name": service_name,
            "acknowledged_by": author or "noc-operator",
            "comment": comment or "Acknowledged via WEBGUARD NOC",
            "status_at_ack": status_at_ack,
            "acknowledged_at": datetime.now(timezone.utc).isoformat(),
        }
        with _state_lock:
            _local_acknowledgements[service_name] = ack_record
        upsert_acknowledgement(service_name, ack_record["acknowledged_by"], ack_record["comment"], status_at_ack)
    elif service_name and action == "remove_ack":
        with _state_lock:
            _local_acknowledgements.pop(service_name, None)
        delete_acknowledgement(service_name)

    return {
        "ok": True,
        "action": action,
        "service_name": service_name,
        "nagios_delivery": delivery,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


def _read_text_safe(path: str) -> str | None:
    if not path or not os.path.isfile(path):
        return None
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as fh:
            return fh.read()
    except OSError:
        return None


def _parse_nagios_host_cfg(content: str | None) -> list[dict[str, Any]]:
    if not content:
        return []
    blocks: list[dict[str, Any]] = []
    cur_type: str | None = None
    cur: dict[str, str] = {}
    for raw in content.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("define ") and line.endswith("{"):
            cur_type = line[len("define "):-1].strip()
            cur = {}
            continue
        if line == "}" and cur_type is not None:
            cur["object_type"] = cur_type
            blocks.append(cur)
            cur_type = None
            cur = {}
            continue
        if cur_type is not None:
            parts = re.split(r"\s+", line, maxsplit=1)
            if len(parts) == 2:
                cur[parts[0]] = parts[1]
    return blocks


def _probe_systemd_services() -> list[dict[str, Any]]:
    targets = [
        ("nagios", "Nagios Core 4.x Engine"),
        ("apache2", "Apache2 Reverse Proxy & Web"),
        ("mysql", "MySQL Telemetry Database"),
        ("webguard-backend", "WEBGUARD Flask API"),
    ]
    results: list[dict[str, Any]] = []
    is_linux = os.name != "nt"
    for unit, label in targets:
        state = "unavailable"
        detail = "systemd runs on Ubuntu host"
        if is_linux:
            try:
                proc = subprocess.run(
                    ["systemctl", "is-active", unit],
                    capture_output=True, text=True, timeout=2, check=False,
                )
                state = (proc.stdout or proc.stderr or "unknown").strip()
                detail = f"systemctl is-active {unit} -> {state}"
            except Exception as exc:
                state = "unknown"
                detail = str(exc)
        results.append({"unit": unit, "label": label, "state": state, "detail": detail})
    return results


def get_devops_stack_info() -> dict[str, Any]:
    """Inspect non-secret Terraform, Ansible, and Nagios Core configuration metadata."""
    root = Config.PROJECT_ROOT

    # 1. Terraform inspection (strictly non-secret outputs and resource types)
    tf_state_path = os.path.join(root, "terraform", "terraform.tfstate")
    tf_outputs: dict[str, Any] = {}
    tf_resources: list[dict[str, str]] = []
    tf_state_present = os.path.isfile(tf_state_path)
    if tf_state_present:
        raw_state = _read_text_safe(tf_state_path)
        if raw_state:
            try:
                parsed_state = json.loads(raw_state)
                for k, v in (parsed_state.get("outputs") or {}).items():
                    if not v.get("sensitive"):
                        tf_outputs[k] = v.get("value")
                for res in parsed_state.get("resources") or []:
                    tf_resources.append({
                        "type": str(res.get("type", "")),
                        "name": str(res.get("name", "")),
                        "mode": str(res.get("mode", "managed")),
                    })
            except ValueError:
                pass

    # 2. Ansible inspection (inventory & non-secret group_vars)
    inv_path = os.path.join(root, "ansible", "inventory", "hosts.ini")
    gvars_path = os.path.join(root, "ansible", "group_vars", "webguard_servers.yml")
    inv_text = _read_text_safe(inv_path) or ""
    gvars_text = _read_text_safe(gvars_path) or ""

    group_vars: dict[str, str] = {}
    for line in gvars_text.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or ":" not in stripped:
            continue
        k, v = stripped.split(":", 1)
        key_clean = k.strip()
        if "password" in key_clean.lower() or "secret" in key_clean.lower():
            continue
        group_vars[key_clean] = v.strip().strip('"').strip("'")

    inventory_hosts: list[str] = [
        line.strip()
        for line in inv_text.splitlines()
        if line.strip() and not line.strip().startswith("#") and not line.strip().startswith("[")
    ]

    # 3. Nagios Core config inspection
    nagios_host_cfg_path = (
        "/usr/local/nagios/etc/objects/webguard-host.cfg"
        if os.path.isfile("/usr/local/nagios/etc/objects/webguard-host.cfg")
        else os.path.join(root, "nagios", "config", "webguard-host.cfg")
    )
    nagios_cmd_cfg_path = (
        "/usr/local/nagios/etc/objects/webguard-commands.cfg"
        if os.path.isfile("/usr/local/nagios/etc/objects/webguard-commands.cfg")
        else os.path.join(root, "nagios", "config", "webguard-commands.cfg")
    )
    nagios_objects = _parse_nagios_host_cfg(_read_text_safe(nagios_host_cfg_path))
    nagios_commands = _parse_nagios_host_cfg(_read_text_safe(nagios_cmd_cfg_path))
    nagios_live = parse_status_dat(Config.NAGIOS_STATUS_FILE)

    return {
        "tools": ["Terraform", "Ansible", "Nagios Core 4.x"],
        "terraform": {
            "state_present": tf_state_present,
            "outputs": tf_outputs,
            "resources": tf_resources,
        },
        "ansible": {
            "inventory_present": os.path.isfile(inv_path),
            "inventory_hosts": inventory_hosts,
            "group_vars": group_vars,
            "playbook_stages": [
                "System Packages & Node.js 20.x",
                "MySQL Database & Schema Setup",
                "Backend, Frontend Build & Systemd Unit",
                "Nagios Core 4.5.3 & Official Plugins 2.4.0",
                "3 Custom Python Plugins & Object Configs",
                "Apache2 VirtualHost & Reverse Proxy",
            ],
        },
        "nagios": {
            "live_available": nagios_live.get("available", False),
            "program": nagios_live.get("program", {}),
            "cmd_pipe_available": bool(Config.NAGIOS_CMD_FILE and os.path.exists(Config.NAGIOS_CMD_FILE)),
            "status_file": Config.NAGIOS_STATUS_FILE,
            "cmd_file": Config.NAGIOS_CMD_FILE,
            "custom_plugins": list(ALLOWED_PLUGINS),
            "objects": nagios_objects,
            "commands": nagios_commands,
        },
        "systemd_services": _probe_systemd_services(),
        "thresholds": {
            "resource_warn_pct": Config.RESOURCE_WARN_THRESHOLD,
            "resource_crit_pct": Config.RESOURCE_CRIT_THRESHOLD,
            "collector_interval_s": Config.COLLECTOR_INTERVAL_SECONDS,
        },
    }
