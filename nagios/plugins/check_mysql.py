#!/usr/bin/env python3
"""
WEBGUARD Nagios Plugin: check_mysql.py
Checks MySQL server connectivity and query latency using environment variables.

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
    import pymysql
except ImportError:
    pymysql = None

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
    parser = argparse.ArgumentParser(description="Nagios plugin to check MySQL connectivity")
    parser.add_argument("-H", "--host", default=None, help="MySQL host (defaults to DB_HOST env var)")
    parser.add_argument("-P", "--port", type=int, default=None, help="MySQL port (defaults to DB_PORT env var)")
    parser.add_argument("-u", "--user", default=None, help="MySQL user (defaults to DB_USER env var)")
    parser.add_argument("-p", "--password", default=None, help="MySQL password (defaults to DB_PASSWORD env var)")
    parser.add_argument("-d", "--database", default=None, help="MySQL database (defaults to DB_NAME env var)")
    parser.add_argument("-w", "--warning-ms", type=float, default=500.0, help="Warning latency in ms")
    parser.add_argument("-c", "--critical-ms", type=float, default=1500.0, help="Critical latency in ms")
    parser.add_argument("-t", "--timeout", type=int, default=5, help="Connection timeout in seconds")
    parser.add_argument("--env-file", default=None, help="Optional path to .env file")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    load_env(args.env_file)

    if pymysql is None:
        print("MYSQL UNKNOWN - Python 'pymysql' library is not installed")
        return STATE_UNKNOWN

    if args.warning_ms >= args.critical_ms:
        print("MYSQL UNKNOWN - Warning threshold must be lower than critical threshold")
        return STATE_UNKNOWN

    host = args.host or os.getenv("DB_HOST", "127.0.0.1")
    port = args.port or int(os.getenv("DB_PORT", "3306"))
    user = args.user or os.getenv("DB_USER", "webguard_user")
    password = args.password if args.password is not None else os.getenv("DB_PASSWORD", "")
    database = args.database or os.getenv("DB_NAME", "webguard")

    if not password:
        print("MYSQL UNKNOWN - DB_PASSWORD environment variable is not set")
        return STATE_UNKNOWN

    start = time.perf_counter()
    connection = None
    try:
        connection = pymysql.connect(
            host=host,
            port=port,
            user=user,
            password=password,
            database=database,
            connect_timeout=args.timeout,
            read_timeout=args.timeout,
        )
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()
            cursor.execute("SHOW GLOBAL STATUS LIKE 'Threads_connected'")
            row = cursor.fetchone()
            threads_connected = int(row[1]) if row else 0
        elapsed_ms = round((time.perf_counter() - start) * 1000.0, 2)
    except pymysql.MySQLError as exc:
        print(f"MYSQL CRITICAL - Connection/query failed on {host}:{port}/{database}: {exc} | query_time=0ms;{args.warning_ms};{args.critical_ms};0")
        return STATE_CRITICAL
    except Exception as exc:
        print(f"MYSQL UNKNOWN - Unexpected error checking MySQL: {exc}")
        return STATE_UNKNOWN
    finally:
        if connection is not None:
            try:
                connection.close()
            except Exception:
                pass

    perfdata = (
        f"query_time={elapsed_ms}ms;{args.warning_ms};{args.critical_ms};0 "
        f"threads_connected={threads_connected};;;0"
    )

    if elapsed_ms >= args.critical_ms:
        print(f"MYSQL CRITICAL - Connected to {database}@{host}:{port} in {elapsed_ms}ms (>= {args.critical_ms}ms) | {perfdata}")
        return STATE_CRITICAL

    if elapsed_ms >= args.warning_ms:
        print(f"MYSQL WARNING - Connected to {database}@{host}:{port} in {elapsed_ms}ms (>= {args.warning_ms}ms) | {perfdata}")
        return STATE_WARNING

    print(f"MYSQL OK - Connected to {database}@{host}:{port} in {elapsed_ms}ms (threads={threads_connected}) | {perfdata}")
    return STATE_OK


if __name__ == "__main__":
    sys.exit(main())
