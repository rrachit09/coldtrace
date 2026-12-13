# ColdTrace Setup Guide

ColdTrace reads an Arduino Uno (temperature/humidity, acceleration, RFID), shows a live dashboard, sends MQTT + phone-call alerts, and adds a **display-only 30-minute temperature forecast** (ColdVault Predict, LightGBM).

## 1. Project layout

```
coldtrace/
├── backend/                 Python (Flask) - API + serial + alerts + forecast
│   ├── app.py               entry point: serves the API and the frontend
│   ├── config.py            ALL settings (reads env vars / .env)
│   ├── ingest.py            serial reader + threshold alert rules
│   ├── alerts.py            cooldown, MQTT, Twilio / ADB calls
│   ├── forecast.py          ColdVault model integration (isolated)
│   ├── state.py  logs.py    shared in-memory data, CSV logging
├── frontend/                static files, no build step
│   ├── index.html  style.css  app.js
├── training/                optional: train the forecast model
│   ├── dataset.py  train.py
├── models/                  put coldvault_model.pkl here
├── docs/HOW_THE_AI_WORKS.md model explanation and limitations
├── coldtrace_logs/          created automatically (CSV logs)
├── .env.example  requirements.txt  SETUP.md
```

**How the two halves talk:** the browser loads `frontend/` from the backend, then polls `GET /api/data` every 1.5 s and renders the JSON. The only write action is `POST /api/test-call`.

## 2. Requirements

- Python 3.10+
- An Arduino Uno sending `TEMP,<c>,<humidity>`, `ACCEL,<x>,<y>,<z>`, `UID,<id>` lines at 9600 baud
- Internet for: Chart.js (loaded from a CDN in the browser), MQTT, Twilio
- No hardware? You can still run the dashboard; the serial thread just keeps retrying (see Troubleshooting)

## 3. Install

Run everything from the **project root** (the folder containing `backend/`).

```bash
python -m venv venv
source venv/bin/activate          # Windows: venv\Scripts\activate
pip install -r requirements.txt
```

## 4. Configure

```bash
cp .env.example .env              # Windows: copy .env.example .env
```

Edit `.env`. Minimum for monitoring: `COLDTRACE_SERIAL_PORT`. For calls add `COLDTRACE_PHONE` (E.164, e.g. `+911234567890`) and the three `TWILIO_*` values from https://www.twilio.com/console. If any are empty, calls report `NOT CONFIGURED` and everything else still works. Set `COLDTRACE_CALL_METHOD=NONE` to turn calls off deliberately.

Also set:
- `MQTT_TOPIC` to a long random string (public brokers let anyone who knows the topic read it)
- `COLDTRACE_KNOWN_UIDS` to your authorised RFID tags (others raise an `UNVERIFIED_UID` alert and a call). The console prints each unknown UID when scanned.

Temperature limits and shock thresholds are in `backend/config.py` (`TEMP_MIN`, `TEMP_MAX`, `TEMP_SHOCK_DELTA`, `ACCEL_SHOCK_DELTA`). Raise `TEMP_MAX` to about 35 for room-temperature demos.

> **Never commit `.env` or paste credentials into code.** If a token was ever shared or committed, rotate it in the Twilio console.

## 5. Run

```bash
python backend/app.py
```

Open http://localhost:5000. You should see `Connected to <port>` in the terminal once the Uno is found.

## 6. Enable the AI forecast (optional)

The forecast needs a trained model at `models/coldvault_model.pkl`. Without it the card shows **UNAVAILABLE** and nothing else is affected.

**Option A - you already have the .pkl:** copy it to `models/`.

**Option B - train it:**

```bash
python training/dataset.py        # downloads data/s1.csv ... s6.csv
python training/train.py          # writes models/coldvault_model.pkl and reports/metrics.json
```

Run both from the project root. Check MAE/RMSE in the output, not only R².

### What the forecast card means

| Status | Meaning |
|---|---|
| WARMING UP | fewer than 5 readings collected |
| INSUFFICIENT DATA | the window covers under 30 of the last 60 minutes |
| OUT OF MODEL RANGE | readings outside -5 to 20 °C; the model would be guessing |
| WITHIN CONFIGURED RANGE | forecast and current value are inside `TEMP_MIN`..`TEMP_MAX` |
| PREDICTED HIGH/LOW EXCURSION | forecast leaves the limits |
| UNAVAILABLE | model missing or errored (reason shown) |

Important limits (see `docs/HOW_THE_AI_WORKS.md`):
- The model was trained on strawberry shipments with **nine** sensors. Your Uno has **one**, so its reading is copied into all nine slots. Treat the forecast as indicative.
- The forecast **never** triggers calls or MQTT. Alerts come only from the threshold rules in `backend/ingest.py`.
- Only load a `.pkl` you trained yourself (joblib files can execute code when loaded).

## 7. Verify

- [ ] Terminal shows `Connected to <port>`; temperature chart moves
- [ ] Scanning an unknown tag creates an `UNVERIFIED_UID` row
- [ ] **Test Real Call** rings your phone (needs `.env` values)
- [ ] After ~30+ minutes of readings, the forecast card shows a prediction
- [ ] Deleting `models/coldvault_model.pkl` and restarting shows UNAVAILABLE while alerts still work

## 8. Troubleshooting

| Problem | Fix |
|---|---|
| `ModuleNotFoundError: serial` | `pip install pyserial` (not `serial`) |
| `Serial error ... Retrying in 3s` | Wrong `COLDTRACE_SERIAL_PORT`, Uno unplugged, or the Arduino IDE serial monitor has the port open. Linux: add yourself to the `dialout` group |
| Dashboard blank / charts missing | The browser needs internet for Chart.js; check the console |
| "Backend unreachable" badge | Backend stopped; check the terminal |
| Call status `NOT CONFIGURED` | Missing `COLDTRACE_PHONE` or a `TWILIO_*` value |
| Call status `FAILED: ...` | Twilio message is shown; trial accounts can only call verified numbers |
| MQTT `paho-mqtt missing` | `pip install paho-mqtt` |
| Test Real Call button errors | `COLDTRACE_PHONE` not set |
| Port 5000 in use | Set `COLDTRACE_PORT=5001` |
| Forecast `UNAVAILABLE` | Read the reason line; usually the model file is missing or `lightgbm` isn't installed |
| `No parquet/csv file found` (training) | Run `training/dataset.py` first, or copy the six shipment files into `data/` |
| Phone/other PC can't open the page | Default binding is this machine only. Set `COLDTRACE_HOST=0.0.0.0` **only on a trusted network** (no login) |

## 9. Security notes

- Secrets live in `.env`, which is git-ignored.
- The server binds to `127.0.0.1` by default; exposing it to a LAN removes that protection and there is no authentication. Put it behind a VPN or reverse proxy with auth if you need remote access.
- `/api/test-call` is POST-only, but anyone who can reach the server can still trigger a call.
- All text rendered in the dashboard is HTML-escaped, since RFID UIDs come from outside.
