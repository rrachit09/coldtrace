"""Shared in-memory state. Always hold `lock` when touching these from more than one thread."""
import threading
from collections import deque

lock = threading.Lock()
sensor_data = []    # {time, temp, humidity}
accel_data = []     # {time, x, y, z}
access_data = []    # {time, status, uid}
alert_data = []     # {time, type, mqtt_status, call_status, message}
temp_history = deque()   # (unix_ts, temp_C) rolling window for the forecast
last = {"temp": None, "accel": None}
last_alert_time = {}
