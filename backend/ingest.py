"""Reads the Arduino Uno's serial lines (TEMP / ACCEL / UID) and raises threshold alerts.
This module does not import the forecast: alerts can never depend on the AI model."""
import math
import time
from datetime import datetime

import config
import logs
import state
from alerts import trigger_alert


def _trim(buf):
    if len(buf) > config.MAX_POINTS:
        buf.pop(0)


def handle_line(line):
    parts = line.split(",")
    tag = parts[0]
    now = datetime.now().strftime("%H:%M:%S")
    pending = None

    with state.lock:
        if tag == "TEMP" and len(parts) >= 3:
            temp, humidity = float(parts[1]), float(parts[2])
            state.sensor_data.append({"time": now, "temp": temp, "humidity": humidity})
            _trim(state.sensor_data)
            logs.append_sensor_log("TEMP", temp, humidity)

            if math.isfinite(temp):  # feed the forecast window
                t = time.time()
                state.temp_history.append((t, temp))
                while state.temp_history and t - state.temp_history[0][0] > config.FORECAST_WINDOW_SEC:
                    state.temp_history.popleft()

            last = state.last["temp"]
            if last is not None and abs(temp - last) >= config.TEMP_SHOCK_DELTA:
                pending = ("TEMP_SHOCK", f"Sudden temperature shock from {last:.1f} to {temp:.1f} degrees Celsius.")
            elif temp > config.TEMP_MAX or temp < config.TEMP_MIN:
                pending = ("TEMP_RANGE", f"Temperature out of safe range at {temp:.1f} degrees Celsius.")
            state.last["temp"] = temp

        elif tag == "ACCEL" and len(parts) >= 4:
            x, y, z = float(parts[1]), float(parts[2]), float(parts[3])
            state.accel_data.append({"time": now, "x": x, "y": y, "z": z})
            _trim(state.accel_data)
            logs.append_sensor_log("ACCEL", x, y, z)

            if state.last["accel"] is not None:
                px, py, pz = state.last["accel"]
                jerk = math.sqrt((x - px) ** 2 + (y - py) ** 2 + (z - pz) ** 2)
                if jerk >= config.ACCEL_SHOCK_DELTA:
                    pending = ("PHYS_SHOCK", f"Unexpected physical shock detected with impact spike {jerk:.2f}.")
            state.last["accel"] = (x, y, z)

        elif tag == "UID" and len(parts) >= 2:
            uid = parts[1].strip().upper()
            status = "GRANTED" if uid in config.KNOWN_UIDS else "DENIED"
            state.access_data.append({"time": now, "status": status, "uid": uid})
            _trim(state.access_data)
            logs.append_access_log(status, uid)
            if status == "DENIED":
                print(f"[UID seen, not in KNOWN_UIDS] {uid}  <- add to COLDTRACE_KNOWN_UIDS to grant it")
                pending = ("UNVERIFIED_UID", f"Unverified RFID card scanned with ID {uid}.")
            else:
                print(f"[UID seen, GRANTED] {uid}")

        elif tag == "ERR":
            print(f"[Uno error] {','.join(parts[1:])}")
        elif tag == "READY":
            print(f"[Uno] {','.join(parts[1:])}")

    if pending:
        trigger_alert(*pending)


def serial_reader():
    """Background thread: read lines from the Uno forever, reconnecting on errors."""
    import serial
    while True:
        try:
            with serial.Serial(config.SERIAL_PORT, config.BAUD_RATE, timeout=2) as ser:
                print(f"Connected to {config.SERIAL_PORT}")
                while True:
                    line = ser.readline().decode("utf-8", errors="ignore").strip()
                    if not line:
                        continue
                    try:
                        handle_line(line)
                    except (ValueError, IndexError):
                        print(f"[skipped malformed line] {line!r}")
        except serial.SerialException as e:
            print(f"Serial error ({e}). Retrying in 3s... check COLDTRACE_SERIAL_PORT.")
            time.sleep(3)
