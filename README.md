# ColdTrace

A cold-chain monitoring system built around an Arduino Uno. It reads temperature, humidity, vibration and RFID badge scans, shows everything on a live web dashboard, and raises alerts by MQTT and phone call when something goes wrong. An optional machine-learning model shows a 30-minute temperature forecast.


## Features

- **Live dashboard** with temperature/humidity and acceleration charts, an alert table and an RFID access log. It is plain HTML, CSS and JS with no build step.
- **Threshold alerts** for out-of-range temperature, sudden temperature shocks, physical shocks, and unauthorised RFID tags.
- **Two alert channels:** MQTT publish and an automated phone call through Twilio (ADB is also supported). A cooldown stops repeated alerts.
- **CSV logging** of sensor readings, alerts and access events.
- **ColdVault Predict (optional):** a LightGBM model that estimates the average temperature 30 minutes ahead. It is display-only and never triggers an alert. See [docs/HOW_THE_AI_WORKS.md](docs/HOW_THE_AI_WORKS.md).

## How it works

```
Arduino Uno ──serial──▶ Flask backend ──JSON──▶ Browser dashboard
(temp, accel, RFID)      │  ingest.py   (reads serial, applies alert rules)
                         │  alerts.py   (cooldown, MQTT, Twilio call)
                         │  forecast.py (optional LightGBM forecast)
                         └─ logs.py     (CSV logs)
```

The browser polls `GET /api/data` every 1.5 seconds. The only write action is `POST /api/test-call`.

The Uno sends one line per reading at 9600 baud:

```
TEMP,<celsius>,<humidity>
ACCEL,<x>,<y>,<z>
UID,<tag id>
```

## Project structure

```
backend/     Flask API, serial reader, alert logic, forecast integration
frontend/    index.html, style.css, app.js
training/    train the forecast model
models/      trained model goes here (not committed)
data/        training data goes here (not committed)
docs/        how the forecasting model works
```

## Quick start

Requires Python 3.10+. Run everything from the project root.

```bash
python -m venv venv
source venv/bin/activate            # Windows: venv\Scripts\activate
pip install -r requirements.txt

cp .env.example .env                # Windows: copy .env.example .env
# edit .env: set COLDTRACE_SERIAL_PORT at minimum

python backend/app.py
```

Then open http://localhost:5000.

No Arduino? The dashboard still starts and the serial reader keeps retrying in the background.

Full setup, troubleshooting and the verification checklist are in [SETUP.md](SETUP.md).

## Configuration

Settings come from environment variables, loaded from `.env`. Copy `.env.example` to `.env` and fill it in. **Never commit `.env`.**

| Variable | Purpose |
|---|---|
| `COLDTRACE_SERIAL_PORT` | Arduino port (`/dev/ttyUSB0`, `COM3`, ...) |
| `COLDTRACE_HOST` / `COLDTRACE_PORT` | Bind address and port. Defaults to `127.0.0.1:5000` |
| `COLDTRACE_CALL_METHOD` | `TWILIO`, `ADB` or `NONE` |
| `COLDTRACE_PHONE` | Number to call, in E.164 format |
| `TWILIO_ACCOUNT_SID` / `TWILIO_AUTH_TOKEN` / `TWILIO_FROM_NUMBER` | Twilio credentials |
| `MQTT_BROKER` / `MQTT_PORT` / `MQTT_TOPIC` | MQTT alert settings. Use a long random topic on a public broker |
| `COLDTRACE_KNOWN_UIDS` | Comma-separated authorised RFID tags |

Temperature limits and shock thresholds (`TEMP_MIN`, `TEMP_MAX`, `TEMP_SHOCK_DELTA`, `ACCEL_SHOCK_DELTA`) are in `backend/config.py`.

## Forecast model (optional)

The forecast needs `models/coldvault_model.pkl`. Without it, the forecast card shows **UNAVAILABLE** and everything else works normally.

To train your own model, put the six shipment CSVs (`s1.csv` to `s6.csv`) in `data/`, then run:

```bash
python training/train.py
```

This writes `models/coldvault_model.pkl` and `reports/metrics.json`.

**Limitations, stated plainly:**

- The model was trained on strawberry shipments recorded with nine sensors. The Uno has one, so its reading is copied into all nine slots. Treat the output as indicative, not exact.
- The last training run reported MAE ≈ 3.1 °C, RMSE ≈ 4.3 °C and R² ≈ 0.76 (`reports/metrics.json`). Compare these against a simple "no change" baseline before trusting the forecast.
- Alerts come only from the threshold rules in `backend/ingest.py`, never from the model.
- Only load a `.pkl` you trained yourself, because joblib files can execute code when loaded.

## Security notes

- The server binds to `127.0.0.1` by default. Setting `COLDTRACE_HOST=0.0.0.0` exposes it to your network, and **there is no authentication**. Only do this on a trusted network or behind a VPN or authenticating reverse proxy.
- Anyone who can reach the server can trigger the test call.
- Public MQTT brokers are readable by anyone who knows the topic.
- RFID UIDs come from outside, so everything shown in the dashboard is HTML-escaped.

## Roadmap

- Authentication for the dashboard
- Multi-horizon forecasts (30 / 60 / 120 min) and trend features
- Support for multiple sensors per shipment

