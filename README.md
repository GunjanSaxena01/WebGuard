# WEBGUARD – Nagios-Based Infrastructure Monitoring and Service Health System

## About the Project (What Is Used & How Everything Works)

WEBGUARD is an end-to-end DevOps infrastructure monitoring and service health system. It automates server setup, monitors live services and system resources with **Nagios Core 4.x**, stores monitoring history in **MySQL**, serves telemetry through a **Python Flask** API, and visualizes everything on a **React** dashboard.

### Technologies Used & Their Role

1. **Terraform (Infrastructure Provisioning)**
   - Provisions the local/VM Ubuntu server target configuration (for WSL2 Ubuntu, VirtualBox, VMware, Multipass, or a remote Ubuntu host).
   - Automatically generates `ansible/inventory/hosts.ini` and `ansible/group_vars/webguard_servers.yml` from Terraform outputs so Ansible targets the exact configured server.

2. **Ansible (Automated Installation & Configuration Management)**
   - Connects to the Ubuntu server using the Terraform-generated inventory and automatically installs and configures the entire stack:
     - **Apache2** (serves the production React dashboard at `/`, proxies `/api` and `/health` to Flask, and serves the Nagios Core web UI at `/nagios`)
     - **MySQL Server** (creates the `webguard` database, `webguard_user` account, and `monitoring_history` / `service_events` tables from `database/schema.sql`)
     - **Python Flask Backend** (creates a virtual environment, writes `/opt/webguard/.env`, and runs it as a `systemd` service `webguard-backend`)
     - **React Frontend** (installs Node dependencies and builds production static files into `frontend/dist`)
     - **Nagios Core 4.5.3 & Official Nagios Plugins 2.4.0** (compiles from source, sets up `nagiosadmin` web login, deploys custom Python plugins and host/service configs, and starts the `nagios` service)

3. **Nagios Core 4.x & Custom Python Plugins (Actual Monitoring Engine)**
   - Monitors **7 targets** on the Ubuntu server:
     1. **Ubuntu Server Availability** (`check-host-alive` / ping)
     2. **Apache Web Server** (`check_http` on port `80`)
     3. **Flask Application Health** (`check_flask.py` → checks `/health` HTTP status and latency)
     4. **MySQL Connectivity** (`check_mysql.py` → connects via PyMySQL, runs `SELECT 1`, checks active threads and latency)
     5. **CPU Usage** (`check_resources.py --metric cpu` → checks CPU % via `psutil`)
     6. **RAM Usage** (`check_resources.py --metric ram` → checks RAM % via `psutil`)
     7. **Disk Usage** (`check_resources.py --metric disk` → checks Disk % via `psutil`)
   - Every check produces one of **4 standard Nagios result states**:
     - **`OK` (Exit Code `0`)**: Service is healthy and within thresholds
     - **`WARNING` (Exit Code `1`)**: Warning threshold exceeded (e.g., resource usage ≥ `75%` or high latency)
     - **`CRITICAL` (Exit Code `2`)**: Service is down, unreachable, or critical threshold reached (≥ `90%`)
     - **`UNKNOWN` (Exit Code `3`)**: Missing configuration/credentials (e.g., unset `DB_PASSWORD`) or invalid check parameters

4. **Python Flask Backend & MySQL Database**
   - Reads Nagios Core's live state file (`/usr/local/nagios/var/status.dat`) and submits external commands to `/usr/local/nagios/var/rw/nagios.cmd` via `nagios_parser.py`, while `monitor.py` collects live CPU (including per-core), RAM/Swap, Disk I/O, Network throughput, and service probes.
   - Periodically writes real CPU/RAM/Disk and Apache/Flask/MySQL latency snapshots to MySQL (`monitoring_history`), records state transitions in `service_events`, and persists operator acknowledgements in `service_acknowledgements`.
   - Exposes REST endpoints: `/health`, `/api/dashboard`, `/api/collect`, `/api/history`, `/api/events`, `/api/nagios/status`, `/api/nagios/command`, `/api/sla`, `/api/stack`, `/api/plugins/run`, and `/api/export/history` (CSV/JSON).

5. **React NOC Operations Console**
   - Multi-view dark-mode operations interface with collapsible navigation and slide-over service deep-dive drawer:
     - **NOC Overview**: Overall system status hero, 4-state Nagios exit-code cards (`OK`, `WARNING`, `CRITICAL`, `UNKNOWN`), SLA availability, network throughput, 7-target service matrix, per-core CPU/RAM/Swap/Disk meters, and interactive telemetry chart.
     - **Services & Nagios**: Filterable service table showing Nagios `HARD`/`SOFT` state, attempts, parsed `perfdata`, and live `nagios.cmd` controls (**Force Check**, **Acknowledge**, **Mute/Enable Alerts**).
     - **Telemetry & SLA**: Time-window selector (`15m`, `1h`, `6h`, `24h`), interactive resource & latency charts with hover tooltips, per-service Avg/P95 latency & availability table, and **CSV/JSON** export.
     - **Incidents & Alerts**: Searchable state-transition audit log and active acknowledgements tracker.
     - **Plugin Lab**: Live runner for the 3 custom Python plugins (`check_resources.py`, `check_flask.py`, `check_mysql.py`) with 4-state exit code (`0/1/2/3`) presets and parsed perfdata output.
     - **DevOps Stack (IaC)**: Live read-only topology for **Terraform**, **Ansible**, **Nagios Core 4.x**, `systemd` unit states, and copyable failure-simulation/recovery CLI runbook.

---

## How to Run Everything

### Step 1: Set Environment Variables (No Hardcoded Passwords)

Copy `.env.example` to `.env` and set `DB_PASSWORD` and `NAGIOS_ADMIN_PASSWORD`.

**Windows PowerShell:**
```powershell
Copy-Item .env.example .env
notepad .env
```

**Ubuntu (Bash):**
```bash
cp .env.example .env
nano .env
export DB_PASSWORD="YourStrongMySQLPassword"
export NAGIOS_ADMIN_PASSWORD="YourStrongNagiosPassword"
```

---

### Step 2: Provision Infrastructure Configuration with Terraform

Edit `terraform/terraform.tfvars` if you are targeting a remote Ubuntu VM IP instead of local `127.0.0.1`.

**Windows PowerShell:**
```powershell
cd terraform
Copy-Item terraform.tfvars.example terraform.tfvars
terraform init
terraform validate
terraform plan
terraform apply -auto-approve
terraform output
```

**Ubuntu (Bash):**
```bash
cd terraform
cp terraform.tfvars.example terraform.tfvars
terraform init
terraform validate
terraform plan
terraform apply -auto-approve
terraform output
```

This generates `ansible/inventory/hosts.ini` and `ansible/group_vars/webguard_servers.yml`.

---

### Step 3: Run Ansible to Install & Configure Everything (Ubuntu)

Run Ansible on Ubuntu (or from WSL2 Ubuntu) to install Apache, MySQL, Flask, React, Nagios Core 4.5.3, and the three custom Python plugins:

```bash
export DB_PASSWORD="YourStrongMySQLPassword"
export NAGIOS_ADMIN_PASSWORD="YourStrongNagiosPassword"

cd ansible
ansible-playbook -i inventory/hosts.ini playbook.yml
```

---

### Step 4: Verify & Manage Nagios Core 4.x (Ubuntu)

Check the Nagios configuration, test all 3 custom plugins, and confirm all system services are active:

```bash
# Validate Nagios configuration syntax
sudo /usr/local/nagios/bin/nagios -v /usr/local/nagios/etc/nagios.cfg

# Check service status (Nagios, Apache, MySQL, Flask Backend)
sudo systemctl status nagios apache2 mysql webguard-backend --no-pager

# Run plugin verification script (tests OK, WARNING, CRITICAL, UNKNOWN exit codes)
bash /opt/webguard/scripts/test_plugins.sh
```

If you need to restart Nagios manually at any time:
```bash
sudo systemctl restart nagios
```

---

### Step 5: Run Flask Backend & React Frontend Manually (Local Development / Testing)

When deployed by Ansible on Ubuntu, Apache and `systemd` (`webguard-backend`) run both automatically.
If you want to run the **backend** and **frontend** manually on Windows PowerShell or Ubuntu:

#### Run Flask Backend
**Windows PowerShell:**
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python app.py
```

**Ubuntu (Bash):**
```bash
python3 -m venv backend/.venv 
source backend/.venv/bin/activate
python -m pip install --upgrade pip
pip install -r backend/requirements.txt
python backend/app.py
```
Backend runs at `http://127.0.0.1:5000` (`/health` and `/api/dashboard`).

#### Run React Frontend
**Windows PowerShell:**
```powershell
cd frontend
npm install
npm run dev
```

**Ubuntu (Bash):**
```bash
cd frontend
npm install
npm run dev -- --host 0.0.0.0
```
Frontend dev server runs at `http://localhost:5173` (Vite automatically proxies `/api` and `/health` to the Flask backend on port `5000`).

To build the production React bundle (`frontend/dist`):
```bash
cd frontend
npm run build
```

---

### Step 6: Access the Dashboard & Nagios URLs

Replace `<SERVER_IP>` with `127.0.0.1` (local) or your Ubuntu VM IP:

| Service / Interface | URL | Notes |
| --- | --- | --- |
| **React Dashboard (Production via Apache)** | `http://<SERVER_IP>:8090/` | Deployed by Ansible on dedicated port `8090` |
| **React Dashboard (Vite Dev Server)** | `http://localhost:5173/` | When running `npm run dev` |
| **Nagios Core 4.x Web UI** | `http://<SERVER_IP>:8090/nagios` | Username: `nagiosadmin`, Password: `$NAGIOS_ADMIN_PASSWORD` |
| **Flask Health Check** | `http://<SERVER_IP>:5000/health` | Also proxied at `http://<SERVER_IP>:8090/health` |
| **Flask Dashboard JSON API** | `http://<SERVER_IP>:5000/api/dashboard` | Also proxied at `http://<SERVER_IP>:8090/api/dashboard` |

---

### Step 7: Run Automated Tests

**Windows PowerShell or Ubuntu:**
```powershell
cd backend
pytest -v tests/test_webguard.py
```

---

### Step 8: Simulate Failures & Recover Services (Demo All 4 Nagios States)

Run these commands on the Ubuntu server to demonstrate live transitions in **Nagios Core** (`http://<SERVER_IP>/nagios`) and the **WEBGUARD Dashboard** (`http://<SERVER_IP>/`):

```bash
# 1. Simulate CRITICAL (Exit Code 2) by stopping a service
sudo bash /opt/webguard/scripts/simulate_failure.sh flask
# Also supported: mysql, apache, all, cpu

# 2. Simulate WARNING (Exit Code 1) by lowering RAM warning threshold
sudo bash /opt/webguard/scripts/simulate_failure.sh warning

# 3. Simulate UNKNOWN (Exit Code 3) by clearing DB_PASSWORD temporarily
sudo bash /opt/webguard/scripts/simulate_failure.sh unknown

# 4. Recover all services, thresholds, and credentials back to OK (Exit Code 0)
sudo bash /opt/webguard/scripts/recover_services.sh
```
