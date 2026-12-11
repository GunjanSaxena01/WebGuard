"""Parser for Nagios Core 4.x status.dat and external command pipe writer."""

from datetime import datetime, timezone
import os
import re
import shlex
import stat
import time
from typing import Any

SERVICE_STATE_MAP = {
    "0": "OK",
    "1": "WARNING",
    "2": "CRITICAL",
    "3": "UNKNOWN",
}

HOST_STATE_MAP = {
    "0": "OK",       # UP in Nagios hoststatus
    "1": "CRITICAL", # DOWN in Nagios hoststatus
    "2": "UNKNOWN",  # UNREACHABLE in Nagios hoststatus
}

HOST_LABEL_MAP = {
    "0": "UP",
    "1": "DOWN",
    "2": "UNREACHABLE",
}

PERF_TOKEN_RE = re.compile(
    r"^(?:'([^']+)'|([^=']+))=([-+]?\d+(?:\.\d+)?)([a-zA-Z%]*)(?:;([^;]*))?(?:;([^;]*))?(?:;([^;]*))?(?:;([^;\s]*))?$"
)


def _to_iso(unix_ts: str | None) -> str | None:
    if not unix_ts:
        return None
    try:
        ts = int(unix_ts)
        if ts <= 0:
            return None
        return datetime.fromtimestamp(ts, tz=timezone.utc).isoformat()
    except ValueError:
        return None


def _to_bool(raw: str | None, default: bool = False) -> bool:
    if raw is None:
        return default
    return raw.strip() == "1"


def _to_float(raw: str | None) -> float | None:
    if raw is None or raw == "":
        return None
    try:
        return round(float(raw), 3)
    except ValueError:
        return None


def _to_int(raw: str | None, default: int = 0) -> int:
    if raw is None or raw == "":
        return default
    try:
        return int(raw)
    except ValueError:
        return default


def parse_performance_data(perf_str: str | None) -> list[dict[str, Any]]:
    """Parse Nagios performance data string into structured metric objects."""
    if not perf_str:
        return []
    try:
        tokens = shlex.split(perf_str)
    except ValueError:
        tokens = perf_str.split()

    metrics: list[dict[str, Any]] = []
    for token in tokens:
        match = PERF_TOKEN_RE.match(token.strip())
        if not match:
            continue
        label = (match.group(1) or match.group(2) or "").strip()
        val_str, uom, warn_s, crit_s, min_s, max_s = match.groups()[2:]
        try:
            value = float(val_str)
        except ValueError:
            continue
        metrics.append({
            "label": label,
            "value": value,
            "uom": uom or "",
            "warn": _to_float(warn_s),
            "crit": _to_float(crit_s),
            "min": _to_float(min_s),
            "max": _to_float(max_s),
        })
    return metrics


def parse_status_dat(file_path: str) -> dict[str, Any]:
    """Parse Nagios status.dat into structured host, service, and program data."""
    if not file_path or not os.path.isfile(file_path):
        return {
            "available": False,
            "status_file": file_path,
            "reason": "Nagios status.dat not found (Nagios Core runs on Ubuntu).",
            "program": {},
            "hosts": [],
            "services": [],
        }

    try:
        with open(file_path, "r", encoding="utf-8", errors="replace") as fh:
            lines = fh.readlines()
    except OSError as exc:
        return {
            "available": False,
            "status_file": file_path,
            "reason": f"Unable to read status.dat: {exc}",
            "program": {},
            "hosts": [],
            "services": [],
        }

    blocks: list[tuple[str, dict[str, str]]] = []
    current_type: str | None = None
    current_data: dict[str, str] = {}

    for raw_line in lines:
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.endswith("{") and current_type is None:
            current_type = line[:-1].strip()
            current_data = {}
            continue
        if line == "}" and current_type is not None:
            blocks.append((current_type, current_data))
            current_type = None
            current_data = {}
            continue
        if current_type is not None and "=" in line:
            key, value = line.split("=", 1)
            current_data[key.strip()] = value.strip()

    program_info: dict[str, Any] = {}
    hosts: list[dict[str, Any]] = []
    services: list[dict[str, Any]] = []

    for block_type, data in blocks:
        if block_type == "info":
            program_info["version"] = data.get("version", "4.x")
            program_info["created"] = _to_iso(data.get("created"))
        elif block_type == "programstatus":
            program_info["nagios_pid"] = data.get("nagios_pid")
            program_info["program_start"] = _to_iso(data.get("program_start"))
            program_info["last_command_check"] = _to_iso(data.get("last_command_check"))
            program_info["enable_notifications"] = _to_bool(data.get("enable_notifications"), True)
            program_info["active_service_checks_enabled"] = _to_bool(
                data.get("active_service_checks_enabled"), True
            )
            program_info["passive_service_checks_enabled"] = _to_bool(
                data.get("passive_service_checks_enabled"), True
            )
            program_info["enable_flap_detection"] = _to_bool(data.get("enable_flap_detection"), True)
        elif block_type == "hoststatus":
            raw_state = data.get("current_state", "3")
            perf_raw = data.get("performance_data", "")
            hosts.append({
                "host_name": data.get("host_name", "unknown"),
                "status": HOST_STATE_MAP.get(raw_state, "UNKNOWN"),
                "host_state_label": HOST_LABEL_MAP.get(raw_state, "UNKNOWN"),
                "plugin_output": data.get("plugin_output", ""),
                "long_plugin_output": data.get("long_plugin_output", ""),
                "performance_data": perf_raw,
                "perfdata": parse_performance_data(perf_raw),
                "last_check": _to_iso(data.get("last_check")),
                "next_check": _to_iso(data.get("next_check")),
                "last_state_change": _to_iso(data.get("last_state_change")),
                "last_hard_state_change": _to_iso(data.get("last_hard_state_change")),
                "current_attempt": data.get("current_attempt"),
                "max_attempts": data.get("max_attempts"),
                "state_type": "HARD" if data.get("state_type") == "1" else ("SOFT" if data.get("state_type") == "0" else None),
                "check_latency": _to_float(data.get("check_latency")),
                "check_execution_time": _to_float(data.get("check_execution_time")),
                "acknowledged": _to_bool(data.get("problem_has_been_acknowledged"), False),
                "notifications_enabled": _to_bool(data.get("notifications_enabled"), True),
                "active_checks_enabled": _to_bool(data.get("active_checks_enabled"), True),
                "scheduled_downtime_depth": _to_int(data.get("scheduled_downtime_depth"), 0),
                "is_flapping": _to_bool(data.get("is_flapping"), False),
                "percent_state_change": _to_float(data.get("percent_state_change")),
            })
        elif block_type == "servicestatus":
            raw_state = data.get("current_state", "3")
            perf_raw = data.get("performance_data", "")
            services.append({
                "host_name": data.get("host_name", "unknown"),
                "service_description": data.get("service_description", "unknown"),
                "status": SERVICE_STATE_MAP.get(raw_state, "UNKNOWN"),
                "plugin_output": data.get("plugin_output", ""),
                "long_plugin_output": data.get("long_plugin_output", ""),
                "performance_data": perf_raw,
                "perfdata": parse_performance_data(perf_raw),
                "last_check": _to_iso(data.get("last_check")),
                "next_check": _to_iso(data.get("next_check")),
                "last_state_change": _to_iso(data.get("last_state_change")),
                "last_hard_state_change": _to_iso(data.get("last_hard_state_change")),
                "current_attempt": data.get("current_attempt"),
                "max_attempts": data.get("max_attempts"),
                "state_type": "HARD" if data.get("state_type") == "1" else ("SOFT" if data.get("state_type") == "0" else None),
                "check_latency": _to_float(data.get("check_latency")),
                "check_execution_time": _to_float(data.get("check_execution_time")),
                "acknowledged": _to_bool(data.get("problem_has_been_acknowledged"), False),
                "notifications_enabled": _to_bool(data.get("notifications_enabled"), True),
                "active_checks_enabled": _to_bool(data.get("active_checks_enabled"), True),
                "scheduled_downtime_depth": _to_int(data.get("scheduled_downtime_depth"), 0),
                "is_flapping": _to_bool(data.get("is_flapping"), False),
                "percent_state_change": _to_float(data.get("percent_state_change")),
            })

    return {
        "available": True,
        "status_file": file_path,
        "program": program_info,
        "hosts": hosts,
        "services": services,
    }


def _sanitize_cmd_field(value: str) -> str:
    """Strip semicolons and newlines so Nagios external commands stay single-record safe."""
    return value.replace(";", ",").replace("\n", " ").replace("\r", " ").strip()


def send_nagios_command(cmd_file: str, command_line: str) -> dict[str, Any]:
    """Write a formatted Nagios external command to nagios.cmd if available."""
    if not cmd_file or not os.path.exists(cmd_file):
        return {
            "delivered": False,
            "cmd_file": cmd_file,
            "command": command_line,
            "reason": "Nagios external command pipe (nagios.cmd) not found on this host.",
        }

    try:
        mode = os.stat(cmd_file).st_mode
        if not (stat.S_ISFIFO(mode) or stat.S_ISREG(mode)):
            return {
                "delivered": False,
                "cmd_file": cmd_file,
                "command": command_line,
                "reason": "nagios.cmd exists but is neither a FIFO pipe nor a regular file.",
            }

        now = int(time.time())
        payload = f"[{now}] {command_line}\n"
        # Open non-blocking when FIFO so we never hang if Nagios daemon is stopped
        flags = os.O_WRONLY | (getattr(os, "O_NONBLOCK", 0) if stat.S_ISFIFO(mode) else 0)
        if stat.S_ISREG(mode):
            flags |= os.O_APPEND
        fd = os.open(cmd_file, flags)
        try:
            os.write(fd, payload.encode("utf-8"))
        finally:
            os.close(fd)
        return {
            "delivered": True,
            "cmd_file": cmd_file,
            "command": payload.strip(),
            "reason": None,
        }
    except OSError as exc:
        return {
            "delivered": False,
            "cmd_file": cmd_file,
            "command": command_line,
            "reason": f"Failed to write to nagios.cmd: {exc}",
        }


def build_nagios_command(
    action: str,
    host_name: str,
    service_name: str | None = None,
    author: str = "webguard-noc",
    comment: str = "Acknowledged via WEBGUARD NOC",
    enabled: bool = True,
) -> tuple[str | None, str | None]:
    """Construct a validated Nagios Core 4.x external command string."""
    now = int(time.time())
    safe_host = _sanitize_cmd_field(host_name or "webguard-ubuntu")
    safe_svc = _sanitize_cmd_field(service_name or "")
    safe_author = _sanitize_cmd_field(author or "webguard-noc")
    safe_comment = _sanitize_cmd_field(comment or "Action via WEBGUARD NOC")

    if action == "force_all_checks":
        return f"SCHEDULE_FORCED_HOST_SVC_CHECKS;{safe_host};{now}", None

    if not safe_svc:
        return None, "service_name is required for service-level Nagios commands."

    if action == "force_check":
        if safe_svc == "Ubuntu Server Availability":
            return f"SCHEDULE_FORCED_HOST_CHECK;{safe_host};{now}", None
        return f"SCHEDULE_FORCED_SVC_CHECK;{safe_host};{safe_svc};{now}", None

    if action == "acknowledge":
        if safe_svc == "Ubuntu Server Availability":
            return f"ACKNOWLEDGE_HOST_PROBLEM;{safe_host};2;1;1;{safe_author};{safe_comment}", None
        return f"ACKNOWLEDGE_SVC_PROBLEM;{safe_host};{safe_svc};2;1;1;{safe_author};{safe_comment}", None

    if action == "remove_ack":
        if safe_svc == "Ubuntu Server Availability":
            return f"REMOVE_HOST_ACKNOWLEDGEMENT;{safe_host}", None
        return f"REMOVE_SVC_ACKNOWLEDGEMENT;{safe_host};{safe_svc}", None

    if action == "toggle_notifications":
        if safe_svc == "Ubuntu Server Availability":
            verb = "ENABLE_HOST_NOTIFICATIONS" if enabled else "DISABLE_HOST_NOTIFICATIONS"
            return f"{verb};{safe_host}", None
        verb = "ENABLE_SVC_NOTIFICATIONS" if enabled else "DISABLE_SVC_NOTIFICATIONS"
        return f"{verb};{safe_host};{safe_svc}", None

    if action == "add_comment":
        if safe_svc == "Ubuntu Server Availability":
            return f"ADD_HOST_COMMENT;{safe_host};1;{safe_author};{safe_comment}", None
        return f"ADD_SVC_COMMENT;{safe_host};{safe_svc};1;{safe_author};{safe_comment}", None

    return None, f"Unsupported Nagios command action: {action}"
