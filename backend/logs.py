"""CSV logging."""
import csv
import os
from datetime import datetime

import config


def _now():
    return datetime.now().isoformat(timespec="seconds")


def ensure_log_headers():
    os.makedirs(config.LOG_DIR, exist_ok=True)
    for path, header in (
        (config.SENSOR_LOG, ["timestamp", "type", "value1", "value2", "value3"]),
        (config.ACCESS_LOG, ["timestamp", "status", "uid"]),
        (config.ALERT_LOG, ["timestamp", "alert_type", "phone", "message"]),
    ):
        if not os.path.exists(path):
            with open(path, "w", newline="") as f:
                csv.writer(f).writerow(header)


def _append(path, row):
    with open(path, "a", newline="") as f:
        csv.writer(f).writerow([_now(), *row])


def append_sensor_log(row_type, v1, v2="", v3=""):
    _append(config.SENSOR_LOG, [row_type, v1, v2, v3])


def append_access_log(status, uid):
    _append(config.ACCESS_LOG, [status, uid])


def append_alert_log(alert_type, phone, message):
    _append(config.ALERT_LOG, [alert_type, phone, message])
