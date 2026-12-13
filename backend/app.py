"""ColdTrace backend: JSON API + static file server for the frontend/ folder.

Run from the project root:   python backend/app.py
API:  GET /api/data   POST /api/test-call
"""
import threading

from flask import Flask, jsonify, send_from_directory

import config
import forecast
import logs
import state
from alerts import trigger_alert
from ingest import serial_reader

app = Flask(__name__, static_folder=config.FRONTEND_DIR, static_url_path="/static")


@app.route("/")
def index():
    return send_from_directory(config.FRONTEND_DIR, "index.html")


@app.route("/api/data")
def api_data():
    fc = forecast.get_forecast()  # runs before we take the lock (it takes it internally)
    with state.lock:
        return jsonify({
            "sensor": state.sensor_data[-config.MAX_POINTS:],
            "accel": state.accel_data[-config.MAX_POINTS:],
            "access": list(reversed(state.access_data[-50:])),
            "alerts": list(reversed(state.alert_data[-50:])),
            "mqtt_topic": config.MQTT_TOPIC,
            "phone_number": config.ALERT_PHONE_NUMBER,
            "call_method": config.CALL_METHOD.upper().strip(),
            "limits": {"min": config.TEMP_MIN, "max": config.TEMP_MAX},
            "forecast": fc,
        })


@app.route("/api/test-call", methods=["POST"])
def api_test_call():
    if not config.ALERT_PHONE_NUMBER:
        return jsonify({"status": "error", "message": "COLDTRACE_PHONE not set"}), 400
    trigger_alert("TEST_CALL", "Manual test call triggered from ColdTrace dashboard.", force=True)
    return jsonify({"status": "triggered", "phone": config.ALERT_PHONE_NUMBER})


def main():
    logs.ensure_log_headers()
    shown = "localhost" if config.HOST == "127.0.0.1" else config.HOST
    print(f"Dashboard   -> http://{shown}:{config.PORT}")
    print(f"Call Target -> {config.ALERT_PHONE_NUMBER or '(not set: calls disabled)'} (mode: {config.CALL_METHOD})")
    if config.HOST != "127.0.0.1":
        print("WARNING: dashboard is exposed beyond this machine and has no authentication.")
    threading.Thread(target=serial_reader, daemon=True).start()
    app.run(host=config.HOST, port=config.PORT, debug=False)


if __name__ == "__main__":
    main()
