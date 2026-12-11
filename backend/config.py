"""Configuration loader for WEBGUARD Flask backend."""

import os
import time
from dotenv import load_dotenv

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for env_candidate in ("/opt/webguard/.env", os.path.join(BASE_DIR, ".env")):
    if os.path.isfile(env_candidate):
        load_dotenv(env_candidate, override=False)
        break


class Config:
    APP_START_TIME = time.time()
    PROJECT_ROOT = BASE_DIR

    FLASK_HOST = os.getenv("FLASK_HOST", "0.0.0.0")
    FLASK_PORT = int(os.getenv("FLASK_PORT", "5000"))
    FLASK_DEBUG = os.getenv("FLASK_DEBUG", "false").lower() == "true"

    DB_HOST = os.getenv("DB_HOST", "127.0.0.1")
    DB_PORT = int(os.getenv("DB_PORT", "3306"))
    DB_NAME = os.getenv("DB_NAME", "webguard")
    DB_USER = os.getenv("DB_USER", "webguard_user")
    DB_PASSWORD = os.getenv("DB_PASSWORD", "")

    APACHE_CHECK_URL = os.getenv("APACHE_CHECK_URL", "http://127.0.0.1/")
    FLASK_HEALTH_URL = os.getenv("FLASK_HEALTH_URL", "http://127.0.0.1:5000/health")

    NAGIOS_STATUS_FILE = os.getenv("NAGIOS_STATUS_FILE", "/usr/local/nagios/var/status.dat")
    NAGIOS_CMD_FILE = os.getenv("NAGIOS_CMD_FILE", "/usr/local/nagios/var/rw/nagios.cmd")
    NAGIOS_HOST_NAME = os.getenv("NAGIOS_HOST_NAME", "webguard-ubuntu")
    NAGIOS_CONFIG_DIR = os.getenv("NAGIOS_CONFIG_DIR", "/usr/local/nagios/etc/objects")
    NAGIOS_WEB_URL = os.getenv("NAGIOS_WEB_URL", "/nagios")

    RESOURCE_WARN_THRESHOLD = float(os.getenv("RESOURCE_WARN_THRESHOLD", "75"))
    RESOURCE_CRIT_THRESHOLD = float(os.getenv("RESOURCE_CRIT_THRESHOLD", "90"))
    COLLECTOR_INTERVAL_SECONDS = int(os.getenv("COLLECTOR_INTERVAL_SECONDS", "15"))
