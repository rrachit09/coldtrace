"""All configuration. Secrets and per-machine values come from environment variables
(or a .env file in the project root if python-dotenv is installed)."""
import os

BACKEND_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT_DIR = os.path.dirname(BACKEND_DIR)
FRONTEND_DIR = os.path.join(ROOT_DIR, "frontend")

try:  # optional convenience: load ROOT/.env
    from dotenv import load_dotenv
    load_dotenv(os.path.join(ROOT_DIR, ".env"))
except ImportError:
    pass

# ---- Server ----
HOST = os.environ.get("COLDTRACE_HOST", "127.0.0.1")  # 0.0.0.0 exposes it to your LAN (no auth!)
PORT = int(os.environ.get("COLDTRACE_PORT", "5000"))

# ---- Serial & logs ----
SERIAL_PORT = os.environ.get("COLDTRACE_SERIAL_PORT", "/dev/ttyUSB0")  # Windows: COM3, COM4...
BAUD_RATE = 9600
LOG_DIR = os.path.join(ROOT_DIR, "coldtrace_logs")
SENSOR_LOG = os.path.join(LOG_DIR, "sensor_log.csv")
ACCESS_LOG = os.path.join(LOG_DIR, "access_log.csv")
ALERT_LOG = os.path.join(LOG_DIR, "alert_log.csv")
MAX_POINTS = 200

# ---- RFID: comma-separated uppercase UIDs, e.g. "DE:AD:BE:EF,12:34:56:78" ----
KNOWN_UIDS = {u.strip().upper() for u in os.environ.get("COLDTRACE_KNOWN_UIDS", "").split(",") if u.strip()}

# ---- Phone calls ----
CALL_METHOD = os.environ.get("COLDTRACE_CALL_METHOD", "TWILIO")  # TWILIO | ADB | anything else = disabled
ALERT_PHONE_NUMBER = os.environ.get("COLDTRACE_PHONE", "").strip()  # E.164, e.g. +911234567890
TWILIO_ACCOUNT_SID = os.environ.get("TWILIO_ACCOUNT_SID", "")
TWILIO_AUTH_TOKEN = os.environ.get("TWILIO_AUTH_TOKEN", "")
TWILIO_FROM_NUMBER = os.environ.get("TWILIO_FROM_NUMBER", "")
TWILIO_TRIAL_FALLBACK_URL = "https://webhooks.twilio.com/v1/Voice/Template/voice_text_to_speech"

# ---- MQTT ----
MQTT_BROKER = os.environ.get("MQTT_BROKER", "broker.hivemq.com")
MQTT_PORT = int(os.environ.get("MQTT_PORT", "1883"))
MQTT_TOPIC = os.environ.get("MQTT_TOPIC", "coldtrace/alerts/CHANGE_ME_unique_topic")  # public broker: pick something unguessable
MQTT_USERNAME = os.environ.get("MQTT_USERNAME") or None
MQTT_PASSWORD = os.environ.get("MQTT_PASSWORD") or None

# ---- Alert thresholds ----
ALERT_COOLDOWN_SEC = 60
TEMP_MIN = 2.0
TEMP_MAX = 5.0
TEMP_SHOCK_DELTA = 3.0
ACCEL_SHOCK_DELTA = 1.5

# ---- Forecast (display-only; never triggers calls/MQTT) ----
MODEL_PATH = os.environ.get("COLDVAULT_MODEL", os.path.join(ROOT_DIR, "models", "coldvault_model.pkl"))
FORECAST_WINDOW_SEC = 3600
FORECAST_MIN_COVERAGE = 0.5
FORECAST_MIN_POINTS = 5
FORECAST_VALID_RANGE = (-5.0, 20.0)
FORECAST_CACHE_SEC = 10
