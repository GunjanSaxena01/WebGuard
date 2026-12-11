"""MySQL connectivity and persistence helpers for WEBGUARD."""

from datetime import datetime, timedelta, timezone
import math
import time
from typing import Any
import pymysql
from pymysql.cursors import DictCursor

from config import Config

SCHEMA_STATEMENTS = [
    """
    CREATE TABLE IF NOT EXISTS monitoring_history (
      id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
      cpu_percent DECIMAL(5, 2) NOT NULL,
      ram_percent DECIMAL(5, 2) NOT NULL,
      disk_percent DECIMAL(5, 2) NOT NULL,
      apache_status VARCHAR(16) NOT NULL,
      flask_status VARCHAR(16) NOT NULL,
      mysql_status VARCHAR(16) NOT NULL,
      apache_response_ms DECIMAL(8, 2) NULL,
      flask_response_ms DECIMAL(8, 2) NULL,
      mysql_response_ms DECIMAL(8, 2) NULL,
      overall_status VARCHAR(16) NOT NULL,
      recorded_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
      PRIMARY KEY (id),
      INDEX idx_recorded_at (recorded_at)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS service_events (
      id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
      service_name VARCHAR(64) NOT NULL,
      previous_status VARCHAR(16) NULL,
      new_status VARCHAR(16) NOT NULL,
      message VARCHAR(512) NOT NULL,
      source VARCHAR(32) NOT NULL DEFAULT 'monitor',
      created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
      PRIMARY KEY (id),
      INDEX idx_created_at (created_at),
      INDEX idx_service_name (service_name)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS service_acknowledgements (
      service_name VARCHAR(64) NOT NULL,
      acknowledged_by VARCHAR(64) NOT NULL DEFAULT 'noc-operator',
      comment VARCHAR(512) NOT NULL,
      status_at_ack VARCHAR(16) NOT NULL DEFAULT 'WARNING',
      acknowledged_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
      PRIMARY KEY (service_name)
    )
    """,
]


def get_connection(timeout: int = 3) -> pymysql.connections.Connection:
    """Open a PyMySQL connection using environment configuration."""
    return pymysql.connect(
        host=Config.DB_HOST,
        port=Config.DB_PORT,
        user=Config.DB_USER,
        password=Config.DB_PASSWORD,
        database=Config.DB_NAME,
        connect_timeout=timeout,
        read_timeout=timeout,
        write_timeout=timeout,
        cursorclass=DictCursor,
        autocommit=True,
    )


def check_mysql_health() -> dict[str, Any]:
    """Run a live MySQL connectivity and query latency check."""
    if not Config.DB_PASSWORD:
        return {
            "connected": False,
            "status": "UNKNOWN",
            "response_ms": None,
            "threads_connected": None,
            "message": "DB_PASSWORD is not configured in environment.",
        }

    start = time.perf_counter()
    conn = None
    try:
        conn = get_connection(timeout=3)
        with conn.cursor() as cursor:
            cursor.execute("SELECT 1 AS ok")
            cursor.fetchone()
            cursor.execute("SHOW GLOBAL STATUS LIKE 'Threads_connected'")
            row = cursor.fetchone()
            threads = int(row["Value"]) if row and "Value" in row else None
        elapsed_ms = round((time.perf_counter() - start) * 1000.0, 2)
        if elapsed_ms >= 1500.0:
            status = "CRITICAL"
        elif elapsed_ms >= 500.0:
            status = "WARNING"
        else:
            status = "OK"
        return {
            "connected": True,
            "status": status,
            "response_ms": elapsed_ms,
            "threads_connected": threads,
            "message": f"Connected to {Config.DB_NAME}@{Config.DB_HOST}:{Config.DB_PORT} in {elapsed_ms}ms",
        }
    except pymysql.MySQLError as exc:
        return {
            "connected": False,
            "status": "CRITICAL",
            "response_ms": None,
            "threads_connected": None,
            "message": f"MySQL connection failed: {exc}",
        }
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass


def ensure_tables() -> bool:
    """Ensure required tables exist if MySQL is reachable."""
    if not Config.DB_PASSWORD:
        return False
    conn = None
    try:
        conn = get_connection(timeout=3)
        with conn.cursor() as cursor:
            for stmt in SCHEMA_STATEMENTS:
                cursor.execute(stmt)
        return True
    except pymysql.MySQLError:
        return False
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass


def record_snapshot(snapshot: dict[str, Any]) -> bool:
    """Insert a real monitoring snapshot into monitoring_history."""
    if not Config.DB_PASSWORD:
        return False
    conn = None
    try:
        conn = get_connection(timeout=3)
        with conn.cursor() as cursor:
            cursor.execute(
                """
                INSERT INTO monitoring_history (
                    cpu_percent, ram_percent, disk_percent,
                    apache_status, flask_status, mysql_status,
                    apache_response_ms, flask_response_ms, mysql_response_ms,
                    overall_status
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    snapshot["cpu_percent"],
                    snapshot["ram_percent"],
                    snapshot["disk_percent"],
                    snapshot["apache_status"],
                    snapshot["flask_status"],
                    snapshot["mysql_status"],
                    snapshot.get("apache_response_ms"),
                    snapshot.get("flask_response_ms"),
                    snapshot.get("mysql_response_ms"),
                    snapshot["overall_status"],
                ),
            )
        return True
    except pymysql.MySQLError:
        return False
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass


def record_event(
    service_name: str,
    previous_status: str | None,
    new_status: str,
    message: str,
    source: str = "monitor",
) -> bool:
    """Log a service status transition into service_events."""
    if not Config.DB_PASSWORD:
        return False
    conn = None
    try:
        conn = get_connection(timeout=3)
        with conn.cursor() as cursor:
            cursor.execute(
                """
                INSERT INTO service_events (service_name, previous_status, new_status, message, source)
                VALUES (%s, %s, %s, %s, %s)
                """,
                (service_name, previous_status, new_status, message[:512], source),
            )
        return True
    except pymysql.MySQLError:
        return False
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass


def _normalize_history_row(row: dict[str, Any]) -> dict[str, Any]:
    normalized = dict(row)
    normalized["cpu_percent"] = float(normalized["cpu_percent"])
    normalized["ram_percent"] = float(normalized["ram_percent"])
    normalized["disk_percent"] = float(normalized["disk_percent"])
    for key in ("apache_response_ms", "flask_response_ms", "mysql_response_ms"):
        if normalized.get(key) is not None:
            normalized[key] = float(normalized[key])
    if normalized.get("recorded_at") is not None and hasattr(normalized["recorded_at"], "isoformat"):
        dt = normalized["recorded_at"]
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        normalized["recorded_at"] = dt.isoformat()
    return normalized


def fetch_history(limit: int = 30, hours: float | None = None) -> dict[str, Any]:
    """Fetch recent monitoring snapshots ordered oldest-to-newest for charting."""
    if not Config.DB_PASSWORD:
        return {"available": False, "items": [], "reason": "DB_PASSWORD is not configured."}
    conn = None
    try:
        conn = get_connection(timeout=3)
        with conn.cursor() as cursor:
            if hours is not None and hours > 0:
                cutoff = datetime.now(timezone.utc) - timedelta(hours=hours)
                cursor.execute(
                    """
                    SELECT id, cpu_percent, ram_percent, disk_percent,
                           apache_status, flask_status, mysql_status,
                           apache_response_ms, flask_response_ms, mysql_response_ms,
                           overall_status, recorded_at
                    FROM monitoring_history
                    WHERE recorded_at >= %s
                    ORDER BY id DESC
                    LIMIT %s
                    """,
                    (cutoff.strftime("%Y-%m-%d %H:%M:%S"), limit),
                )
            else:
                cursor.execute(
                    """
                    SELECT id, cpu_percent, ram_percent, disk_percent,
                           apache_status, flask_status, mysql_status,
                           apache_response_ms, flask_response_ms, mysql_response_ms,
                           overall_status, recorded_at
                    FROM monitoring_history
                    ORDER BY id DESC
                    LIMIT %s
                    """,
                    (limit,),
                )
            rows = list(cursor.fetchall())
        rows.reverse()
        items = [_normalize_history_row(row) for row in rows]
        return {"available": True, "items": items, "reason": None}
    except pymysql.MySQLError as exc:
        return {"available": False, "items": [], "reason": str(exc)}
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass


def fetch_events(
    limit: int = 25,
    severity: str | None = None,
    service_name: str | None = None,
) -> dict[str, Any]:
    """Fetch recent service state transition events from MySQL."""
    if not Config.DB_PASSWORD:
        return {"available": False, "items": [], "reason": "DB_PASSWORD is not configured."}
    conn = None
    try:
        conn = get_connection(timeout=3)
        conditions: list[str] = []
        params: list[Any] = []
        if severity and severity.upper() in ("OK", "WARNING", "CRITICAL", "UNKNOWN"):
            conditions.append("new_status = %s")
            params.append(severity.upper())
        if service_name:
            conditions.append("service_name = %s")
            params.append(service_name)
        where_clause = f"WHERE {' AND '.join(conditions)}" if conditions else ""
        params.append(limit)

        with conn.cursor() as cursor:
            cursor.execute(
                f"""
                SELECT id, service_name, previous_status, new_status, message, source, created_at
                FROM service_events
                {where_clause}
                ORDER BY id DESC
                LIMIT %s
                """,
                tuple(params),
            )
            rows = list(cursor.fetchall())
        for row in rows:
            if row.get("created_at") is not None and hasattr(row["created_at"], "isoformat"):
                dt = row["created_at"]
                if dt.tzinfo is None:
                    dt = dt.replace(tzinfo=timezone.utc)
                row["created_at"] = dt.isoformat()
        return {"available": True, "items": rows, "reason": None}
    except pymysql.MySQLError as exc:
        return {"available": False, "items": [], "reason": str(exc)}
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass


def compute_sla_from_items(items: list[dict[str, Any]], events: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """Compute SLA availability, latency percentiles, and resource averages from history rows."""
    total = len(items)
    if total == 0:
        return {
            "sample_count": 0,
            "overall_availability_pct": None,
            "services": {
                "apache": {"availability_pct": None, "avg_ms": None, "p95_ms": None},
                "flask": {"availability_pct": None, "avg_ms": None, "p95_ms": None},
                "mysql": {"availability_pct": None, "avg_ms": None, "p95_ms": None},
            },
            "resources_avg": {"cpu_percent": None, "ram_percent": None, "disk_percent": None},
            "state_distribution": {"OK": 0, "WARNING": 0, "CRITICAL": 0, "UNKNOWN": 0},
            "incident_count": len([e for e in (events or []) if e.get("new_status") in ("CRITICAL", "WARNING")]),
        }

    def pct_ok(field: str, allow_warning: bool = True) -> float:
        ok_states = {"OK", "WARNING"} if allow_warning else {"OK"}
        healthy = sum(1 for row in items if str(row.get(field, "")).upper() in ok_states)
        return round((healthy / total) * 100.0, 2)

    def latency_stats(field: str) -> tuple[float | None, float | None]:
        vals = sorted(float(row[field]) for row in items if row.get(field) is not None)
        if not vals:
            return None, None
        avg_val = round(sum(vals) / len(vals), 2)
        p95_idx = min(len(vals) - 1, max(0, math.ceil(0.95 * len(vals)) - 1))
        p95_val = round(vals[p95_idx], 2)
        return avg_val, p95_val

    dist = {"OK": 0, "WARNING": 0, "CRITICAL": 0, "UNKNOWN": 0}
    for row in items:
        st = str(row.get("overall_status", "UNKNOWN")).upper()
        dist[st] = dist.get(st, 0) + 1

    ap_avg, ap_p95 = latency_stats("apache_response_ms")
    fl_avg, fl_p95 = latency_stats("flask_response_ms")
    my_avg, my_p95 = latency_stats("mysql_response_ms")

    return {
        "sample_count": total,
        "overall_availability_pct": pct_ok("overall_status", allow_warning=True),
        "strict_ok_pct": pct_ok("overall_status", allow_warning=False),
        "services": {
            "apache": {"availability_pct": pct_ok("apache_status"), "avg_ms": ap_avg, "p95_ms": ap_p95},
            "flask": {"availability_pct": pct_ok("flask_status"), "avg_ms": fl_avg, "p95_ms": fl_p95},
            "mysql": {"availability_pct": pct_ok("mysql_status"), "avg_ms": my_avg, "p95_ms": my_p95},
        },
        "resources_avg": {
            "cpu_percent": round(sum(float(r["cpu_percent"]) for r in items) / total, 1),
            "ram_percent": round(sum(float(r["ram_percent"]) for r in items) / total, 1),
            "disk_percent": round(sum(float(r["disk_percent"]) for r in items) / total, 1),
        },
        "state_distribution": dist,
        "incident_count": len([e for e in (events or []) if e.get("new_status") in ("CRITICAL", "WARNING")]),
    }


def upsert_acknowledgement(
    service_name: str,
    acknowledged_by: str,
    comment: str,
    status_at_ack: str = "WARNING",
) -> bool:
    """Persist an incident acknowledgement in MySQL."""
    if not Config.DB_PASSWORD:
        return False
    conn = None
    try:
        conn = get_connection(timeout=3)
        with conn.cursor() as cursor:
            cursor.execute(
                """
                INSERT INTO service_acknowledgements (service_name, acknowledged_by, comment, status_at_ack)
                VALUES (%s, %s, %s, %s)
                ON DUPLICATE KEY UPDATE
                  acknowledged_by = VALUES(acknowledged_by),
                  comment = VALUES(comment),
                  status_at_ack = VALUES(status_at_ack),
                  acknowledged_at = CURRENT_TIMESTAMP
                """,
                (service_name[:64], acknowledged_by[:64], comment[:512], status_at_ack[:16]),
            )
        return True
    except pymysql.MySQLError:
        return False
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass


def delete_acknowledgement(service_name: str) -> bool:
    """Remove an incident acknowledgement from MySQL."""
    if not Config.DB_PASSWORD:
        return False
    conn = None
    try:
        conn = get_connection(timeout=3)
        with conn.cursor() as cursor:
            cursor.execute(
                "DELETE FROM service_acknowledgements WHERE service_name = %s",
                (service_name[:64],),
            )
        return True
    except pymysql.MySQLError:
        return False
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass


def fetch_acknowledgements() -> dict[str, dict[str, Any]]:
    """Fetch active acknowledgements indexed by service_name."""
    if not Config.DB_PASSWORD:
        return {}
    conn = None
    try:
        conn = get_connection(timeout=3)
        with conn.cursor() as cursor:
            cursor.execute(
                """
                SELECT service_name, acknowledged_by, comment, status_at_ack, acknowledged_at
                FROM service_acknowledgements
                """
            )
            rows = list(cursor.fetchall())
        result: dict[str, dict[str, Any]] = {}
        for row in rows:
            ack_at = row.get("acknowledged_at")
            if ack_at is not None and hasattr(ack_at, "isoformat"):
                if ack_at.tzinfo is None:
                    ack_at = ack_at.replace(tzinfo=timezone.utc)
                row["acknowledged_at"] = ack_at.isoformat()
            result[row["service_name"]] = row
        return result
    except pymysql.MySQLError:
        return {}
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass
