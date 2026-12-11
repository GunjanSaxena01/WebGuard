"""WEBGUARD Flask Backend Application."""

import csv
from datetime import datetime, timezone
import io
import os
from flask import Flask, Response, jsonify, request

from config import Config
from db import check_mysql_health, compute_sla_from_items, fetch_events, fetch_history
from monitor import (
    collect_monitoring_snapshot,
    execute_nagios_action,
    get_devops_stack_info,
    run_custom_plugin,
    start_background_collector,
)
from nagios_parser import parse_status_dat


def create_app(start_collector: bool = True) -> Flask:
    app = Flask(__name__)

    @app.after_request
    def add_cors_headers(response):
        response.headers["Access-Control-Allow-Origin"] = "*"
        response.headers["Access-Control-Allow-Headers"] = "Content-Type, Authorization"
        response.headers["Access-Control-Allow-Methods"] = "GET, POST, OPTIONS"
        return response

    @app.route("/health", methods=["GET"])
    def health():
        mysql = check_mysql_health()
        app_status = "ok" if mysql["connected"] else "degraded"
        return jsonify({
            "status": app_status,
            "service": "webguard-flask",
            "mysql": mysql["status"],
            "uptime_seconds": int(max(0, datetime.now(timezone.utc).timestamp() - Config.APP_START_TIME)),
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }), 200

    @app.route("/api/dashboard", methods=["GET"])
    def dashboard():
        data = collect_monitoring_snapshot(persist=False)
        return jsonify(data), 200

    @app.route("/api/collect", methods=["POST"])
    def collect_now():
        data = collect_monitoring_snapshot(persist=True)
        return jsonify(data), 200

    @app.route("/api/history", methods=["GET"])
    def history():
        limit = request.args.get("limit", default=60, type=int)
        limit = max(1, min(limit, 500))
        hours = request.args.get("hours", default=None, type=float)
        return jsonify(fetch_history(limit=limit, hours=hours)), 200

    @app.route("/api/events", methods=["GET"])
    def events():
        limit = request.args.get("limit", default=40, type=int)
        limit = max(1, min(limit, 200))
        severity = request.args.get("severity", default=None, type=str)
        service_name = request.args.get("service", default=None, type=str)
        return jsonify(fetch_events(limit=limit, severity=severity, service_name=service_name)), 200

    @app.route("/api/nagios/status", methods=["GET"])
    def nagios_status():
        data = parse_status_dat(Config.NAGIOS_STATUS_FILE)
        return jsonify(data), 200

    @app.route("/api/sla", methods=["GET"])
    def sla_report():
        hours = request.args.get("hours", default=24.0, type=float)
        hours = max(0.25, min(hours, 168.0))
        history_res = fetch_history(limit=500, hours=hours)
        events_res = fetch_events(limit=100)
        if history_res["available"]:
            items = history_res["items"]
            source = "mysql"
        else:
            snap = collect_monitoring_snapshot(persist=False)
            items = snap.get("history", [])
            source = snap.get("history_source", "memory_session")
        report = compute_sla_from_items(items, events_res.get("items", []))
        return jsonify({
            "window_hours": hours,
            "source": source,
            "sla": report,
            "history": items,
        }), 200

    @app.route("/api/stack", methods=["GET"])
    def devops_stack():
        return jsonify(get_devops_stack_info()), 200

    @app.route("/api/plugins/run", methods=["POST"])
    def run_plugin():
        payload = request.get_json(silent=True) or {}
        plugin_name = str(payload.get("plugin", "")).strip()
        params = payload.get("params") or {}
        if not isinstance(params, dict):
            return jsonify({"error": "params must be a JSON object"}), 400
        try:
            result = run_custom_plugin(plugin_name, params)
            return jsonify(result), 200
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 400
        except FileNotFoundError as exc:
            return jsonify({"error": str(exc)}), 404
        except Exception as exc:
            return jsonify({"error": f"Plugin execution error: {exc}"}), 500

    @app.route("/api/nagios/command", methods=["POST"])
    def nagios_command():
        payload = request.get_json(silent=True) or {}
        action = str(payload.get("action", "")).strip()
        service_name = payload.get("service_name")
        author = str(payload.get("author", "noc-operator")).strip() or "noc-operator"
        comment = str(payload.get("comment", "Action via WEBGUARD NOC")).strip() or "Action via WEBGUARD NOC"
        enabled = bool(payload.get("enabled", True))
        status_at_ack = str(payload.get("status_at_ack", "WARNING")).strip() or "WARNING"

        res = execute_nagios_action(
            action=action,
            service_name=service_name,
            author=author,
            comment=comment,
            enabled=enabled,
            status_at_ack=status_at_ack,
        )
        if not res.get("ok"):
            return jsonify(res), 400
        return jsonify(res), 200

    @app.route("/api/export/history", methods=["GET"])
    def export_history():
        fmt = request.args.get("format", default="csv", type=str).lower()
        limit = request.args.get("limit", default=200, type=int)
        limit = max(1, min(limit, 500))
        hours = request.args.get("hours", default=None, type=float)

        hist_res = fetch_history(limit=limit, hours=hours)
        if hist_res["available"]:
            items = hist_res["items"]
        else:
            items = collect_monitoring_snapshot(persist=False).get("history", [])

        if fmt == "json":
            return Response(
                jsonify({"exported_at": datetime.now(timezone.utc).isoformat(), "count": len(items), "items": items}).get_data(as_text=True),
                mimetype="application/json",
                headers={"Content-Disposition": "attachment; filename=webguard-telemetry.json"},
            )

        output = io.StringIO()
        fieldnames = [
            "id",
            "recorded_at",
            "overall_status",
            "cpu_percent",
            "ram_percent",
            "disk_percent",
            "apache_status",
            "apache_response_ms",
            "flask_status",
            "flask_response_ms",
            "mysql_status",
            "mysql_response_ms",
        ]
        writer = csv.DictWriter(output, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        for row in items:
            writer.writerow(row)

        return Response(
            output.getvalue(),
            mimetype="text/csv",
            headers={"Content-Disposition": "attachment; filename=webguard-telemetry.csv"},
        )

    if start_collector and os.getenv("WEBGUARD_DISABLE_COLLECTOR", "false").lower() != "true":
        start_background_collector()

    return app


app = create_app(start_collector=False)

if __name__ == "__main__":
    live_app = create_app(start_collector=True)
    live_app.run(host=Config.FLASK_HOST, port=Config.FLASK_PORT, debug=Config.FLASK_DEBUG)
