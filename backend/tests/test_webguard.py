"""Automated tests for WEBGUARD plugins, Nagios status parser, and Flask API."""

import os
import subprocess
import sys
from unittest.mock import patch

import pytest

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
BACKEND_DIR = os.path.join(PROJECT_ROOT, "backend")
PLUGINS_DIR = os.path.join(PROJECT_ROOT, "nagios", "plugins")

if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

os.environ["WEBGUARD_DISABLE_COLLECTOR"] = "true"

from app import create_app  # noqa: E402
from nagios_parser import parse_performance_data, parse_status_dat  # noqa: E402


SAMPLE_STATUS_DAT = """
info {
    created=1700000100
    version=4.5.3
}

programstatus {
    nagios_pid=1234
    program_start=1700000000
    last_command_check=1700000095
    enable_notifications=1
    active_service_checks_enabled=1
    enable_flap_detection=1
}

hoststatus {
    host_name=webguard-ubuntu
    current_state=0
    state_type=1
    plugin_output=PING OK - Packet loss = 0%, RTA = 0.05 ms
    last_check=1700000090
    next_check=1700000150
    last_state_change=1700000000
    current_attempt=1
    max_attempts=3
    check_latency=0.012
    check_execution_time=0.051
    problem_has_been_acknowledged=0
    notifications_enabled=1
    is_flapping=0
}

servicestatus {
    host_name=webguard-ubuntu
    service_description=Apache Web Server
    current_state=0
    state_type=1
    plugin_output=HTTP OK: HTTP/1.1 200 OK - 1542 bytes in 0.002 second response time
    performance_data=time=0.002100s;;;0.000000 size=1542B;;;0
    last_check=1700000090
    next_check=1700000150
    last_state_change=1700000000
    current_attempt=1
    max_attempts=2
    check_latency=0.005
    check_execution_time=0.018
    problem_has_been_acknowledged=0
    notifications_enabled=1
    is_flapping=0
}

servicestatus {
    host_name=webguard-ubuntu
    service_description=Flask Application Health
    current_state=2
    state_type=1
    plugin_output=FLASK CRITICAL - Connection failed to http://127.0.0.1:5000/health
    performance_data=response_time=0ms;1000.0;3000.0;0
    last_check=1700000092
    next_check=1700000152
    last_state_change=1700000092
    current_attempt=2
    max_attempts=2
    check_latency=0.010
    check_execution_time=0.044
    problem_has_been_acknowledged=0
    notifications_enabled=1
    is_flapping=0
}

servicestatus {
    host_name=webguard-ubuntu
    service_description=CPU Usage
    current_state=1
    state_type=0
    plugin_output=CPU WARNING - CPU usage is 81.2%
    performance_data=cpu=81.2%;75.0;90.0;0;100
    last_check=1700000094
    next_check=1700000154
    last_state_change=1700000094
    current_attempt=1
    max_attempts=2
    check_latency=0.025
    check_execution_time=0.512
    problem_has_been_acknowledged=1
    notifications_enabled=1
    is_flapping=1
}

servicestatus {
    host_name=webguard-ubuntu
    service_description=MySQL Connectivity
    current_state=3
    state_type=1
    plugin_output=MYSQL UNKNOWN - DB_PASSWORD environment variable is not set
    performance_data=
    last_check=1700000095
    next_check=1700000155
    last_state_change=1700000095
    current_attempt=1
    max_attempts=2
}
"""


def test_only_three_custom_plugins_exist():
    py_files = sorted(f for f in os.listdir(PLUGINS_DIR) if f.endswith(".py"))
    assert py_files == ["check_flask.py", "check_mysql.py", "check_resources.py"]


def test_parse_performance_data():
    parsed = parse_performance_data("cpu=81.2%;75.0;90.0;0;100 time=0.002s;;;0")
    assert len(parsed) == 2
    assert parsed[0]["label"] == "cpu"
    assert parsed[0]["value"] == 81.2
    assert parsed[0]["uom"] == "%"
    assert parsed[0]["warn"] == 75.0
    assert parsed[0]["crit"] == 90.0
    assert parsed[1]["label"] == "time"
    assert parsed[1]["uom"] == "s"


def test_parse_status_dat_missing_file(tmp_path):
    missing = str(tmp_path / "does_not_exist.dat")
    result = parse_status_dat(missing)
    assert result["available"] is False
    assert result["services"] == []


def test_parse_status_dat_valid_states(tmp_path):
    status_file = tmp_path / "status.dat"
    status_file.write_text(SAMPLE_STATUS_DAT, encoding="utf-8")

    parsed = parse_status_dat(str(status_file))
    assert parsed["available"] is True
    assert parsed["program"]["version"] == "4.5.3"
    assert parsed["program"]["nagios_pid"] == "1234"
    assert parsed["program"]["enable_notifications"] is True
    assert parsed["hosts"][0]["status"] == "OK"
    assert parsed["hosts"][0]["host_state_label"] == "UP"
    assert parsed["hosts"][0]["state_type"] == "HARD"

    by_name = {svc["service_description"]: svc for svc in parsed["services"]}
    assert by_name["Apache Web Server"]["status"] == "OK"
    assert len(by_name["Apache Web Server"]["perfdata"]) == 2
    assert by_name["CPU Usage"]["status"] == "WARNING"
    assert by_name["CPU Usage"]["state_type"] == "SOFT"
    assert by_name["CPU Usage"]["acknowledged"] is True
    assert by_name["CPU Usage"]["is_flapping"] is True
    assert by_name["Flask Application Health"]["status"] == "CRITICAL"
    assert by_name["MySQL Connectivity"]["status"] == "UNKNOWN"


def test_check_resources_all_four_nagios_exit_codes():
    plugin = os.path.join(PLUGINS_DIR, "check_resources.py")

    ok_proc = subprocess.run(
        [sys.executable, plugin, "--metric", "ram", "-w", "99.9", "-c", "100.0", "--cpu-interval", "0.1"],
        capture_output=True, text=True, check=False,
    )
    assert ok_proc.returncode == 0
    assert "RAM OK" in ok_proc.stdout

    warn_proc = subprocess.run(
        [sys.executable, plugin, "--metric", "ram", "-w", "0.1", "-c", "100.0", "--cpu-interval", "0.1"],
        capture_output=True, text=True, check=False,
    )
    assert warn_proc.returncode == 1
    assert "RAM WARNING" in warn_proc.stdout

    crit_proc = subprocess.run(
        [sys.executable, plugin, "--metric", "ram", "-w", "0.1", "-c", "0.2", "--cpu-interval", "0.1"],
        capture_output=True, text=True, check=False,
    )
    assert crit_proc.returncode == 2
    assert "RAM CRITICAL" in crit_proc.stdout

    unk_proc = subprocess.run(
        [sys.executable, plugin, "--metric", "ram", "-w", "90", "-c", "75", "--cpu-interval", "0.1"],
        capture_output=True, text=True, check=False,
    )
    assert unk_proc.returncode == 3
    assert "RESOURCES UNKNOWN" in unk_proc.stdout


def test_check_flask_plugin_unknown_on_invalid_thresholds():
    plugin = os.path.join(PLUGINS_DIR, "check_flask.py")
    proc = subprocess.run(
        [sys.executable, plugin, "-w", "3000", "-c", "1000"],
        capture_output=True, text=True, check=False,
    )
    assert proc.returncode == 3
    assert "FLASK UNKNOWN" in proc.stdout


def test_check_resources_plugin_runs():
    plugin = os.path.join(PLUGINS_DIR, "check_resources.py")
    proc = subprocess.run(
        [sys.executable, plugin, "--metric", "all", "--cpu-interval", "0.1"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode in (0, 1, 2)
    assert "RESOURCES " in proc.stdout
    assert "cpu=" in proc.stdout
    assert "ram=" in proc.stdout
    assert "disk=" in proc.stdout


def test_check_resources_individual_metrics():
    plugin = os.path.join(PLUGINS_DIR, "check_resources.py")
    for metric in ("cpu", "ram", "disk"):
        proc = subprocess.run(
            [sys.executable, plugin, "--metric", metric, "--cpu-interval", "0.1"],
            capture_output=True,
            text=True,
            check=False,
        )
        assert proc.returncode in (0, 1, 2)
        assert f"{metric}=" in proc.stdout


def test_check_flask_plugin_critical_when_unreachable():
    plugin = os.path.join(PLUGINS_DIR, "check_flask.py")
    proc = subprocess.run(
        [sys.executable, plugin, "--url", "http://127.0.0.1:59999/health", "--timeout", "1"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 2
    assert "FLASK CRITICAL" in proc.stdout


def test_check_mysql_plugin_unknown_without_password():
    plugin = os.path.join(PLUGINS_DIR, "check_mysql.py")
    env = os.environ.copy()
    env.pop("DB_PASSWORD", None)
    proc = subprocess.run(
        [sys.executable, plugin, "--password", ""],
        capture_output=True,
        text=True,
        env=env,
        check=False,
    )
    assert proc.returncode == 3
    assert "MYSQL UNKNOWN" in proc.stdout


def test_flask_health_and_dashboard_endpoints(tmp_path):
    status_file = tmp_path / "status.dat"
    status_file.write_text(SAMPLE_STATUS_DAT, encoding="utf-8")

    # Clear DB_PASSWORD so test runs deterministically without external MySQL socket delays
    with (
        patch("config.Config.NAGIOS_STATUS_FILE", str(status_file)),
        patch("config.Config.DB_PASSWORD", ""),
    ):
        app = create_app(start_collector=False)
        client = app.test_client()

        health_resp = client.get("/health")
        assert health_resp.status_code == 200
        health_json = health_resp.get_json()
        assert health_json["service"] == "webguard-flask"
        assert health_json["status"] in ("ok", "degraded")

        dash_resp = client.get("/api/dashboard")
        assert dash_resp.status_code == 200
        dash_json = dash_resp.get_json()
        assert dash_json["nagios"]["available"] is True
        assert len(dash_json["services"]) == 7
        summary = dash_json["summary"]
        assert summary["ok_count"] + summary["warning_count"] + summary["critical_count"] + summary["unknown_count"] == 7
        assert summary["warning_count"] >= 1
        assert summary["critical_count"] >= 1
        assert summary["unknown_count"] >= 1
        assert "cpu_percent" in dash_json["resources"]
        assert "ram_percent" in dash_json["resources"]
        assert "disk_percent" in dash_json["resources"]
        assert "sla" in dash_json

        collect_resp = client.post("/api/collect")
        assert collect_resp.status_code == 200
        collect_json = collect_resp.get_json()
        assert len(collect_json["history"]) >= 1

        nagios_resp = client.get("/api/nagios/status")
        assert nagios_resp.status_code == 200
        assert nagios_resp.get_json()["available"] is True

        sla_resp = client.get("/api/sla?hours=24")
        assert sla_resp.status_code == 200
        assert "sla" in sla_resp.get_json()

        stack_resp = client.get("/api/stack")
        assert stack_resp.status_code == 200
        stack_json = stack_resp.get_json()
        assert stack_json["tools"] == ["Terraform", "Ansible", "Nagios Core 4.x"]
        assert len(stack_json["nagios"]["custom_plugins"]) == 3

        csv_resp = client.get("/api/export/history?format=csv")
        assert csv_resp.status_code == 200
        assert "text/csv" in csv_resp.content_type
        assert "cpu_percent" in csv_resp.get_data(as_text=True)

        json_resp = client.get("/api/export/history?format=json")
        assert json_resp.status_code == 200
        assert "application/json" in json_resp.content_type


def test_plugin_runner_endpoint_security_and_execution():
    app = create_app(start_collector=False)
    client = app.test_client()

    # Reject disallowed plugin
    bad_resp = client.post("/api/plugins/run", json={"plugin": "../../etc/passwd"})
    assert bad_resp.status_code == 400

    # Execute allowlisted check_resources.py
    ok_resp = client.post(
        "/api/plugins/run",
        json={"plugin": "check_resources.py", "params": {"metric": "ram", "warning": 99.9, "critical": 100.0}},
    )
    assert ok_resp.status_code == 200
    body = ok_resp.get_json()
    assert body["exit_code"] == 0
    assert body["state"] == "OK"
    assert len(body["perfdata"]) == 1


def test_nagios_external_command_endpoint(tmp_path):
    cmd_file = tmp_path / "nagios.cmd"
    cmd_file.write_text("", encoding="utf-8")

    with (
        patch("config.Config.NAGIOS_CMD_FILE", str(cmd_file)),
        patch("config.Config.NAGIOS_HOST_NAME", "Gunjan"),
        patch("config.Config.DB_PASSWORD", ""),
    ):
        app = create_app(start_collector=False)
        client = app.test_client()

        resp = client.post(
            "/api/nagios/command",
            json={"action": "force_check", "service_name": "Apache Web Server"},
        )
        assert resp.status_code == 200
        data = resp.get_json()
        assert data["ok"] is True
        assert data["nagios_delivery"]["delivered"] is True
        written = cmd_file.read_text(encoding="utf-8")
        assert "SCHEDULE_FORCED_SVC_CHECK;Gunjan;Apache Web Server;" in written

        ack_resp = client.post(
            "/api/nagios/command",
            json={
                "action": "acknowledge",
                "service_name": "CPU Usage",
                "author": "sre-admin",
                "comment": "Investigating spike",
            },
        )
        assert ack_resp.status_code == 200
        assert "ACKNOWLEDGE_SVC_PROBLEM;Gunjan;CPU Usage;" in cmd_file.read_text(encoding="utf-8")
