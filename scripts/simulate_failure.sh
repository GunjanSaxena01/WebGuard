#!/usr/bin/env bash
# ==============================================================================
# WEBGUARD Failure & State Simulation Script (Ubuntu)
# Demonstrates Nagios CRITICAL, WARNING, and UNKNOWN states (plus recovery to OK).
# Usage:
#   sudo bash simulate_failure.sh [flask|mysql|apache|warning|unknown|cpu|all]
# ==============================================================================
set -euo pipefail

TARGET="${1:-flask}"
NAGIOS_CMD="/usr/local/nagios/var/rw/nagios.cmd"
NAGIOS_HOST_CFG="/usr/local/nagios/etc/objects/webguard-host.cfg"
ENV_FILE="/opt/webguard/.env"
HOST_NAME="Gunjan"

force_nagios_check() {
  local service_desc="$1"
  local now
  now=$(date +%s)
  if [[ -p "$NAGIOS_CMD" ]]; then
    printf "[%lu] SCHEDULE_FORCED_SVC_CHECK;%s;%s;%lu\n" "$now" "$HOST_NAME" "$service_desc" "$now" > "$NAGIOS_CMD"
  fi
}

simulate_flask() {
  echo "[WEBGUARD] Stopping Flask backend service (webguard-backend)..."
  sudo systemctl stop webguard-backend
  force_nagios_check "Flask Application Health"
  echo "[WEBGUARD] Flask stopped -> Nagios 'Flask Application Health' will report CRITICAL (exit 2)."
}

simulate_mysql() {
  echo "[WEBGUARD] Stopping MySQL service (mysql)..."
  sudo systemctl stop mysql
  force_nagios_check "MySQL Connectivity"
  echo "[WEBGUARD] MySQL stopped -> Nagios 'MySQL Connectivity' will report CRITICAL (exit 2)."
}

simulate_apache() {
  echo "[WEBGUARD] Stopping Apache web server (apache2)..."
  sudo systemctl stop apache2
  force_nagios_check "Apache Web Server"
  echo "[WEBGUARD] Apache stopped -> Nagios 'Apache Web Server' will report CRITICAL (exit 2)."
}

simulate_warning() {
  echo "[WEBGUARD] Triggering WARNING state on RAM Usage (exit 1)..."
  if [[ -f "$NAGIOS_HOST_CFG" ]]; then
    if [[ ! -f /tmp/webguard-host.cfg.bak ]]; then
      cp "$NAGIOS_HOST_CFG" /tmp/webguard-host.cfg.bak
    fi
    sed -i 's/check_webguard_resources!ram!75!90/check_webguard_resources!ram!1!99/' "$NAGIOS_HOST_CFG"
    sudo systemctl reload nagios
    sleep 1
    force_nagios_check "RAM Usage"
  fi
  echo "[WEBGUARD] RAM warning threshold lowered to 1% -> Nagios 'RAM Usage' will report WARNING (exit 1)."
}

simulate_unknown() {
  echo "[WEBGUARD] Triggering UNKNOWN state on MySQL Connectivity (exit 3)..."
  if [[ -f "$ENV_FILE" ]]; then
    if [[ ! -f /tmp/webguard.env.bak ]]; then
      cp "$ENV_FILE" /tmp/webguard.env.bak
    fi
    sed -i 's/^DB_PASSWORD=.*/DB_PASSWORD=/' "$ENV_FILE"
    force_nagios_check "MySQL Connectivity"
  fi
  echo "[WEBGUARD] DB_PASSWORD cleared temporarily -> Nagios 'MySQL Connectivity' will report UNKNOWN (exit 3)."
}

simulate_cpu() {
  echo "[WEBGUARD] Starting temporary CPU load workers for 60 seconds..."
  local cores
  cores=$(nproc || echo 2)
  for ((i = 1; i <= cores; i++)); do
    timeout 60s python3 -c "while True: pass" >/dev/null 2>&1 &
    echo $! >> /tmp/webguard_cpu_stress.pids
  done
  force_nagios_check "CPU Usage"
  echo "[WEBGUARD] CPU stress running -> Nagios 'CPU Usage' will reflect elevated load."
}

case "$TARGET" in
  flask)
    simulate_flask
    ;;
  mysql)
    simulate_mysql
    ;;
  apache)
    simulate_apache
    ;;
  warning)
    simulate_warning
    ;;
  unknown)
    simulate_unknown
    ;;
  cpu)
    simulate_cpu
    ;;
  all)
    simulate_flask
    simulate_mysql
    simulate_apache
    ;;
  *)
    echo "Usage: sudo bash $0 [flask|mysql|apache|warning|unknown|cpu|all]"
    exit 1
    ;;
esac

echo "[WEBGUARD] Verify plugin output with: /opt/webguard/scripts/test_plugins.sh"
echo "[WEBGUARD] Restore normal OK state with: sudo bash /opt/webguard/scripts/recover_services.sh"
