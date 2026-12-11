#!/usr/bin/env bash
# ==============================================================================
# WEBGUARD Service Recovery Script (Ubuntu)
# Restores stopped services, thresholds, and credentials -> Nagios returns to OK.
# Usage:
#   sudo bash recover_services.sh
# ==============================================================================
set -euo pipefail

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

echo "[WEBGUARD] Stopping any temporary CPU load workers..."
if [[ -f /tmp/webguard_cpu_stress.pids ]]; then
  while read -r pid; do
    kill "$pid" 2>/dev/null || true
  done < /tmp/webguard_cpu_stress.pids
  rm -f /tmp/webguard_cpu_stress.pids
fi

if [[ -f /tmp/webguard.env.bak ]]; then
  echo "[WEBGUARD] Restoring original /opt/webguard/.env..."
  mv /tmp/webguard.env.bak "$ENV_FILE"
fi

if [[ -f /tmp/webguard-host.cfg.bak ]]; then
  echo "[WEBGUARD] Restoring original Nagios threshold config..."
  mv /tmp/webguard-host.cfg.bak "$NAGIOS_HOST_CFG"
  sudo systemctl reload nagios || true
fi

echo "[WEBGUARD] Starting MySQL..."
sudo systemctl start mysql

echo "[WEBGUARD] Starting Flask backend (webguard-backend)..."
sudo systemctl start webguard-backend

echo "[WEBGUARD] Starting Apache web server (apache2)..."
sudo systemctl start apache2

echo "[WEBGUARD] Ensuring Nagios Core is running..."
sudo systemctl start nagios

sleep 2

for svc in "Apache Web Server" "Flask Application Health" "MySQL Connectivity" "CPU Usage" "RAM Usage" "Disk Usage"; do
  force_nagios_check "$svc"
done

echo "[WEBGUARD] All services recovered and Nagios re-checks scheduled (OK state)."
echo "[WEBGUARD] Run /opt/webguard/scripts/test_plugins.sh to confirm OK states."
