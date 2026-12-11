#!/usr/bin/env bash
# ==============================================================================
# WEBGUARD Nagios Plugin Verification Script (Ubuntu)
# Executes the three custom Python plugins and demonstrates all 4 Nagios states:
#   0 = OK | 1 = WARNING | 2 = CRITICAL | 3 = UNKNOWN
# ==============================================================================
set -u

ENV_FILE="/opt/webguard/.env"
PLUGIN_DIR="/usr/local/nagios/libexec"

run_check() {
  local label="$1"
  shift
  echo "--- $label ---"
  "$@"
  local rc=$?
  echo "Exit Code: $rc (0=OK, 1=WARNING, 2=CRITICAL, 3=UNKNOWN)"
  echo
}

echo "=== Live Service Checks (Expected OK = 0) ==="
run_check "check_flask.py (Live)" python3 "$PLUGIN_DIR/check_flask.py" --env-file "$ENV_FILE"
run_check "check_mysql.py (Live)" python3 "$PLUGIN_DIR/check_mysql.py" --env-file "$ENV_FILE"
run_check "check_resources.py (Live)" python3 "$PLUGIN_DIR/check_resources.py" --metric all

echo "=== 4-State Exit Code Verification (OK / WARNING / CRITICAL / UNKNOWN) ==="
run_check "0 = OK (check_resources.py -w 95 -c 99)" python3 "$PLUGIN_DIR/check_resources.py" --metric ram -w 95 -c 99
run_check "1 = WARNING (check_resources.py -w 0.1 -c 99.9)" python3 "$PLUGIN_DIR/check_resources.py" --metric ram -w 0.1 -c 99.9
run_check "2 = CRITICAL (check_flask.py unreachable port)" python3 "$PLUGIN_DIR/check_flask.py" --url http://127.0.0.1:59999/health --timeout 1
run_check "3 = UNKNOWN (check_mysql.py missing DB password)" python3 "$PLUGIN_DIR/check_mysql.py" --password ""

run_check "Nagios Config Validation" sudo /usr/local/nagios/bin/nagios -v /usr/local/nagios/etc/nagios.cfg
