"""Alert dispatch: cooldown + log + MQTT publish + phone call (Twilio or ADB)."""
import base64
import json
import subprocess
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime
from xml.sax.saxutils import escape as xml_escape

import config
import logs
import state


def _set(record, key, value):
    with state.lock:
        record[key] = value


def _twilio_post(form_fields):
    sid = config.TWILIO_ACCOUNT_SID.strip()
    endpoint = f"https://api.twilio.com/2010-04-01/Accounts/{sid}/Calls.json"
    data = urllib.parse.urlencode(form_fields).encode("utf-8")
    creds = f"{sid}:{config.TWILIO_AUTH_TOKEN.strip()}".encode("utf-8")
    req = urllib.request.Request(
        endpoint, data=data, method="POST",
        headers={"Authorization": "Basic " + base64.b64encode(creds).decode("ascii"),
                 "Content-Type": "application/x-www-form-urlencoded"},
    )
    with urllib.request.urlopen(req, timeout=15) as resp:
        return json.loads(resp.read().decode("utf-8", errors="ignore"))


def _place_twilio_call(record, spoken_text):
    sid = config.TWILIO_ACCOUNT_SID.strip()
    token = config.TWILIO_AUTH_TOKEN.strip()
    from_num = config.TWILIO_FROM_NUMBER.strip()
    to_num = config.ALERT_PHONE_NUMBER.strip()

    if not (sid and token and from_num and to_num):
        _set(record, "call_status", "NOT CONFIGURED (set TWILIO_* and COLDTRACE_PHONE)")
        print("[Twilio skipped] not configured")
        return

    safe_text = xml_escape(spoken_text)
    twiml = (
        f'<Response><Say voice="alice">ColdTrace emergency alert. {safe_text}</Say>'
        f'<Pause length="1"/><Say voice="alice">{safe_text}</Say></Response>'
    )
    try:
        res = _twilio_post({"To": to_num, "From": from_num, "Twiml": twiml})
        _set(record, "call_status", "RINGING")
        print(f"[Twilio Call Placed] -> {to_num} (SID: {res.get('sid', 'OK')})")
    except urllib.error.HTTPError as e:
        err_body = e.read().decode("utf-8", errors="ignore")
        if e.code in (400, 403):  # some trial accounts block inline TwiML: retry with Twilio's template
            try:
                res = _twilio_post({"To": to_num, "From": from_num, "Url": config.TWILIO_TRIAL_FALLBACK_URL})
                _set(record, "call_status", "RINGING (TRIAL)")
                print(f"[Twilio Trial Call Placed] -> {to_num} (SID: {res.get('sid', 'OK')})")
                return
            except urllib.error.HTTPError as e2:
                err_body = e2.read().decode("utf-8", errors="ignore")
            except Exception as e2:
                err_body = str(e2)
        short = err_body
        try:
            short = json.loads(err_body).get("message", err_body)
        except Exception:
            pass
        _set(record, "call_status", f"FAILED: {short[:60]}")
        print(f"[Twilio Error] {short}")
    except Exception as e:
        _set(record, "call_status", f"FAILED: {str(e)[:60]}")
        print(f"[Twilio Error] {e}")


def _place_adb_call(record):
    """Backup mode: real SIM call via a spare Android phone on USB."""
    cmd = ["adb", "shell", "am", "start", "-a", "android.intent.action.CALL",
           "-d", f"tel:{config.ALERT_PHONE_NUMBER.strip()}"]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=10)
        if proc.returncode == 0 and "Error" not in proc.stdout:
            _set(record, "call_status", "DIALING (USB)")
            print(f"[ADB USB Call Dialed] -> {config.ALERT_PHONE_NUMBER}")
        else:
            err = (proc.stderr or proc.stdout or "ADB error").strip()
            _set(record, "call_status", f"FAILED: {err[:60]}")
            print(f"[ADB Error] {err}")
    except FileNotFoundError:
        _set(record, "call_status", "FAILED: adb not installed")
    except Exception as e:
        _set(record, "call_status", f"FAILED: {str(e)[:60]}")


def _publish_mqtt(record, payload):
    try:
        import paho.mqtt.publish as publish
    except ImportError:
        _set(record, "mqtt_status", "ERROR: paho-mqtt missing")
        print("[MQTT Error] paho-mqtt not installed. Run: pip install paho-mqtt")
        return
    auth = None
    if config.MQTT_USERNAME:
        auth = {"username": config.MQTT_USERNAME, "password": config.MQTT_PASSWORD or ""}
    try:
        publish.single(config.MQTT_TOPIC, payload=payload, hostname=config.MQTT_BROKER,
                       port=config.MQTT_PORT, qos=1, auth=auth)
        _set(record, "mqtt_status", "SENT")
        print(f"[MQTT published] {config.MQTT_BROKER}:{config.MQTT_PORT} | {config.MQTT_TOPIC}")
    except Exception as e:
        _set(record, "mqtt_status", f"FAILED ({e})")
        print(f"[MQTT Error] {e}")


def _dispatch_alert(record, payload, spoken_text):
    threading.Thread(target=_publish_mqtt, args=(record, payload), daemon=True).start()
    method = config.CALL_METHOD.upper().strip()
    if method == "TWILIO":
        threading.Thread(target=_place_twilio_call, args=(record, spoken_text), daemon=True).start()
    elif method == "ADB":
        threading.Thread(target=_place_adb_call, args=(record,), daemon=True).start()
    else:
        _set(record, "call_status", "DISABLED")


def trigger_alert(alert_type, message, force=False):
    """Apply cooldown, log, publish over MQTT, and call. Returns False if suppressed by cooldown."""
    now_ts = time.time()
    with state.lock:
        if not force and now_ts - state.last_alert_time.get(alert_type, 0) < config.ALERT_COOLDOWN_SEC:
            return False
        state.last_alert_time[alert_type] = now_ts
        record = {"time": datetime.now().strftime("%H:%M:%S"), "type": alert_type,
                  "mqtt_status": "SENDING", "call_status": "DIALING...", "message": message}
        state.alert_data.append(record)
        if len(state.alert_data) > config.MAX_POINTS:
            state.alert_data.pop(0)
        logs.append_alert_log(alert_type, config.ALERT_PHONE_NUMBER, message)

    print(f"[ALERT - {alert_type}] {message}")
    _dispatch_alert(record, f"{alert_type}: {message}", message)
    return True
