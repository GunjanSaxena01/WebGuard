#!/usr/bin/env python3
"""
WEBGUARD Nagios Plugin: check_flask.py
Checks the health endpoint of the Flask backend application.

Nagios Exit Codes:
  0 = OK
  1 = WARNING
  2 = CRITICAL
  3 = UNKNOWN
"""

import argparse
import os
import sys
import time

try:
    import requests
except ImportError:
    requests = None

try:
    from dotenv import load_dotenv
except ImportError:
    load_dotenv = None

STATE_OK = 0
STATE_WARNING = 1
STATE_CRITICAL = 2
STATE_UNKNOWN = 3

DEFAULT_ENV_PATHS = (
    "/opt/webguard/.env",
    os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), ".env"),
)


def load_env(env_file: str | None = None) -> None:
    """Load environment variables from .env if present."""
    if load_dotenv is None:
        return
    if env_file and os.path.isfile(env_file):
        load_dotenv(env_file, override=False)
        return
    for candidate in DEFAULT_ENV_PATHS:
        if os.path.isfile(candidate):
            load_dotenv(candidate, override=False)
            break


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Nagios plugin to check Flask /health endpoint")
    parser.add_argument(
        "-u", "--url",
        default=None,
        help="Flask health URL (defaults to FLASK_HEALTH_URL env var or http://127.0.0.1:5000/health)",
    )
    parser.add_argument("-w", "--warning-ms", type=float, default=1000.0, help="Warning response time in ms")
    parser.add_argument("-c", "--critical-ms", type=float, default=3000.0, help="Critical response time in ms")
    parser.add_argument("-t", "--timeout", type=float, default=5.0, help="HTTP request timeout in seconds")
    parser.add_argument("--env-file", default=None, help="Optional path to .env file")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    load_env(args.env_file)

    if requests is None:
        print("FLASK UNKNOWN - Python 'requests' library is not installed")
        return STATE_UNKNOWN

    if args.warning_ms >= args.critical_ms:
        print("FLASK UNKNOWN - Warning threshold must be lower than critical threshold")
        return STATE_UNKNOWN

    url = args.url or os.getenv("FLASK_HEALTH_URL", "http://127.0.0.1:5000/health")
    start = time.perf_counter()

    try:
        response = requests.get(url, timeout=args.timeout)
        elapsed_ms = round((time.perf_counter() - start) * 1000.0, 2)
    except requests.exceptions.Timeout:
        print(f"FLASK CRITICAL - Request to {url} timed out after {args.timeout}s | response_time={args.timeout * 1000:.2f}ms;{args.warning_ms};{args.critical_ms};0")
        return STATE_CRITICAL
    except requests.exceptions.RequestException as exc:
        print(f"FLASK CRITICAL - Connection failed to {url}: {exc} | response_time=0ms;{args.warning_ms};{args.critical_ms};0")
        return STATE_CRITICAL

    perfdata = f"response_time={elapsed_ms}ms;{args.warning_ms};{args.critical_ms};0"

    if response.status_code >= 500:
        print(f"FLASK CRITICAL - HTTP {response.status_code} from {url} in {elapsed_ms}ms | {perfdata}")
        return STATE_CRITICAL

    if response.status_code != 200:
        print(f"FLASK WARNING - Unexpected HTTP {response.status_code} from {url} in {elapsed_ms}ms | {perfdata}")
        return STATE_WARNING

    try:
        payload = response.json()
    except ValueError:
        print(f"FLASK WARNING - HTTP 200 from {url} but invalid JSON body ({elapsed_ms}ms) | {perfdata}")
        return STATE_WARNING

    app_status = str(payload.get("status", "unknown")).lower()
    if app_status not in ("ok", "healthy", "degraded"):
        print(f"FLASK CRITICAL - Health endpoint reported status='{app_status}' ({elapsed_ms}ms) | {perfdata}")
        return STATE_CRITICAL

    if elapsed_ms >= args.critical_ms:
        print(f"FLASK CRITICAL - Response time {elapsed_ms}ms >= {args.critical_ms}ms | {perfdata}")
        return STATE_CRITICAL

    if elapsed_ms >= args.warning_ms:
        print(f"FLASK WARNING - Response time {elapsed_ms}ms >= {args.warning_ms}ms | {perfdata}")
        return STATE_WARNING

    print(f"FLASK OK - HTTP 200 (status={app_status}) in {elapsed_ms}ms | {perfdata}")
    return STATE_OK


if __name__ == "__main__":
    sys.exit(main())
