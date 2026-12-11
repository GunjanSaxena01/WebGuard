#!/usr/bin/env python3
"""
WEBGUARD Nagios Plugin: check_resources.py
Monitors CPU, RAM, and Disk utilization using psutil.

Supports checking all resources at once (--metric all) or an individual
resource (--metric cpu|ram|disk) so Nagios can report distinct service states.

Nagios Exit Codes:
  0 = OK
  1 = WARNING
  2 = CRITICAL
  3 = UNKNOWN
"""

import argparse
import os
import sys

try:
    import psutil
except ImportError:
    psutil = None

STATE_OK = 0
STATE_WARNING = 1
STATE_CRITICAL = 2
STATE_UNKNOWN = 3


def default_disk_path() -> str:
    """Return the root filesystem path for the current OS."""
    if os.name == "nt":
        return os.getenv("SystemDrive", "C:") + "\\"
    return "/"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Nagios plugin to check CPU, RAM, and Disk usage")
    parser.add_argument(
        "-m", "--metric",
        choices=("all", "cpu", "ram", "disk"),
        default="all",
        help="Resource metric to evaluate (default: all)",
    )
    parser.add_argument("-w", "--warning", type=float, default=75.0, help="Warning threshold percentage")
    parser.add_argument("-c", "--critical", type=float, default=90.0, help="Critical threshold percentage")
    parser.add_argument("-p", "--path", default=default_disk_path(), help="Disk mount path to check")
    parser.add_argument("--cpu-interval", type=float, default=0.5, help="CPU sampling interval in seconds")
    return parser.parse_args()


def evaluate_metric(value: float, warn: float, crit: float) -> int:
    if value >= crit:
        return STATE_CRITICAL
    if value >= warn:
        return STATE_WARNING
    return STATE_OK


def state_label(code: int) -> str:
    return {
        STATE_OK: "OK",
        STATE_WARNING: "WARNING",
        STATE_CRITICAL: "CRITICAL",
    }.get(code, "UNKNOWN")


def main() -> int:
    args = parse_args()

    if psutil is None:
        print("RESOURCES UNKNOWN - Python 'psutil' library is not installed")
        return STATE_UNKNOWN

    if args.warning >= args.critical:
        print("RESOURCES UNKNOWN - Warning threshold must be lower than critical threshold")
        return STATE_UNKNOWN

    try:
        cpu_pct = round(float(psutil.cpu_percent(interval=args.cpu_interval)), 1)
        ram = psutil.virtual_memory()
        ram_pct = round(float(ram.percent), 1)
        disk = psutil.disk_usage(args.path)
        disk_pct = round(float(disk.percent), 1)
    except Exception as exc:
        print(f"RESOURCES UNKNOWN - Failed to collect system metrics: {exc}")
        return STATE_UNKNOWN

    metrics = {
        "cpu": ("CPU", cpu_pct),
        "ram": ("RAM", ram_pct),
        "disk": ("Disk", disk_pct),
    }

    if args.metric != "all":
        label, value = metrics[args.metric]
        state = evaluate_metric(value, args.warning, args.critical)
        status_text = state_label(state)
        perfdata = f"{args.metric}={value}%;{args.warning};{args.critical};0;100"
        extra = ""
        if args.metric == "ram":
            used_gb = round(ram.used / (1024 ** 3), 2)
            total_gb = round(ram.total / (1024 ** 3), 2)
            extra = f" ({used_gb}/{total_gb} GB)"
        elif args.metric == "disk":
            used_gb = round(disk.used / (1024 ** 3), 2)
            total_gb = round(disk.total / (1024 ** 3), 2)
            extra = f" ({used_gb}/{total_gb} GB on {args.path})"
        print(f"{label.upper()} {status_text} - {label} usage is {value}%{extra} | {perfdata}")
        return state

    states = [
        evaluate_metric(cpu_pct, args.warning, args.critical),
        evaluate_metric(ram_pct, args.warning, args.critical),
        evaluate_metric(disk_pct, args.warning, args.critical),
    ]
    overall = max(states)
    status_text = state_label(overall)
    perfdata = (
        f"cpu={cpu_pct}%;{args.warning};{args.critical};0;100 "
        f"ram={ram_pct}%;{args.warning};{args.critical};0;100 "
        f"disk={disk_pct}%;{args.warning};{args.critical};0;100"
    )
    print(
        f"RESOURCES {status_text} - CPU: {cpu_pct}%, RAM: {ram_pct}%, Disk: {disk_pct}% | {perfdata}"
    )
    return overall


if __name__ == "__main__":
    sys.exit(main())
