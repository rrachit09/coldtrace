# ColdTrace

A cold-chain monitoring prototype built around an Arduino Uno. It reads temperature, humidity, vibration and RFID badge scans, shows everything on a live web dashboard, and raises alerts by MQTT and phone call when something goes wrong. An optional machine-learning model shows a 30-minute temperature forecast.

> **Status:** v1 is a hobby prototype, not production software. The dashboard has no login and the temperature sensor is low-accuracy (see [Known limitations](#known-limitations)). A more robust v2 is planned (see [Roadmap](#roadmap)).

<!-- Add a screenshot of the dashboard here:
![ColdTrace dashboard](docs/dashboard.png)
-->

## Features

- **Live dashboard** with temperature/humidity and acceleration charts, an alert table and an RFID access log. It is plain HTML, CSS and JS with no build step.
- **Threshold alerts** for out-of-range temperature, sudden temperature shocks, physical shocks, and unauthorised RFID tags.
- **Two alert channels:** MQTT publish and an automated phone call through Twilio (ADB is also supported). A cooldown stops repeated alerts.
- **CSV logging** of sensor readings, alerts and access events.
- **ColdVault Predict (optional):** a LightGBM model that estimates the average temperature 30 minutes ahead. It is display-only and never triggers an alert. See [docs/HOW_THE_AI_WORKS.md](docs/HOW_THE_AI_WORKS.md).

## How it works

```
Arduino Uno ──USB serial──▶ Flask backend ──JSON──▶ Browser dashboard
DHT11, ADXL345, RC522        │  ingest.py   (reads serial, applies alert rules)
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
ERR,<message>
READY,<message>
```

The Uno only reports raw data. All alert rules and the list of authorised RFID tags live on the Python side, so you can change them without re-flashing the board.

## Project structure

```
backend/     Flask API, serial reader, alert logic, forecast integration
frontend/    index.html, style.css, app.js
firmware/    Arduino sketch for the Uno
hardware/    wiring diagram and parts list
training/    train the forecast model
models/      trained model goes here (not committed)
data/        training data goes here (not committed)
docs/        how the forecasting model works
```

## Hardware

### Parts

| Part | Role | Notes |
|---|---|---|
| Arduino Uno | Microcontroller | Connects to the PC over USB |
| DHT11 | Temperature and humidity | Low accuracy, see [Known limitations](#known-limitations) |
| ADXL345 breakout | Accelerometer (I2C) | Detects physical shocks |
| RC522 module | RFID reader (SPI) | Reads the tag UID |
| 2 x LED (green, red) | Status lights | Green blinks when a tag is read |
| 2 x 220 ohm resistors | LED current limiting | One per LED |
| Breadboard and jumper wires | Wiring | |

### Wiring

```mermaid
flowchart LR
    DHT["DHT11<br/>VCC to 5V, GND to GND"]
    ADXL["ADXL345 (I2C)<br/>VCC to 3.3V, GND to GND"]
    RFID["RC522 RFID (SPI)<br/>3.3V ONLY, GND to GND"]
    UNO["Arduino Uno"]
    LG["220 ohm + Green LED, then GND"]
    LR["220 ohm + Red LED, then GND"]

    DHT ---|"DATA to D2"| UNO
    ADXL ---|"SDA to A4<br/>SCL to A5"| UNO
    RFID ---|"RST to D9<br/>SS to D10<br/>MOSI to D11<br/>MISO to D12<br/>SCK to D13"| UNO
    UNO ---|"D7"| LG
    UNO ---|"D8"| LR
```

A hand-drawn version of this diagram can also be saved as `hardware/circuit-diagram.png`.

| Module | Module pin | Uno pin |
|---|---|---|
| DHT11 | DATA | D2 |
| DHT11 | VCC / GND | 5V / GND |
| ADXL345 | SDA | A4 |
| ADXL345 | SCL | A5 |
| ADXL345 | VCC / GND | 3.3V / GND |
| RC522 | RST | D9 |
| RC522 | SDA (SS) | D10 |
| RC522 | MOSI | D11 |
| RC522 | MISO | D12 |
| RC522 | SCK | D13 |
| RC522 | 3.3V / GND | 3.3V / GND |
| Green LED | anode via 220 ohm | D7 |
| Red LED | anode via 220 ohm | D8 |

Both LED cathodes go to GND.

**Important:**
- Power the RC522 from **3.3V only**. 5V can damage it.
- If you use a bare 4-pin DHT11 instead of a 3-pin module, add a 10 kilohm pull-up resistor between DATA and VCC.
- Check your ADXL345 breakout's supply voltage rating before powering it.

### Firmware

The sketch is in [`firmware/coldtrace_uno/coldtrace_uno.ino`](firmware/coldtrace_uno/coldtrace_uno.ino).

1. Install these libraries from the Arduino IDE Library Manager:
   - DHT sensor library (Adafruit) and Adafruit Unified Sensor
   - Adafruit ADXL345
   - MFRC522 (miguelbalboa)
2. Open the sketch, select **Arduino Uno** and your port, then upload.
3. Open the Serial Monitor at 9600 baud. You should see `READY,...` followed by `TEMP` and `ACCEL` lines every 2 seconds, and `UID,...` when you scan a tag.
4. **Close the Serial Monitor** before starting the Python backend, because only one program can use the port at a time.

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

Then open http://localhost:5000. You should see `Connected to <port>` in the terminal.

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
| `COLDTRACE_KNOWN_UIDS` | Comma-separated authorised RFID tags. Unknown tags raise an alert |

Temperature limits and shock thresholds (`TEMP_MIN`, `TEMP_MAX`, `TEMP_SHOCK_DELTA`, `ACCEL_SHOCK_DELTA`) are in `backend/config.py`.

## Forecast model (optional)

The forecast needs `models/coldvault_model.pkl`. Without it, the forecast card shows **UNAVAILABLE** and everything else works normally.

To train your own model, put the six shipment CSVs (`s1.csv` to `s6.csv`) in `data/`, then run:

```bash
python training/train.py
```

This writes `models/coldvault_model.pkl` and `reports/metrics.json`. The training data is not included in this repository.

## Known limitations

- **DHT11 accuracy.** It measures 0 to 50 C with about 2 C accuracy and whole-degree resolution, while cold-chain limits are around 2 to 5 C. Expect noisy readings and occasional false alerts. A DHT22 or DS18B20 is a better fit and is planned for v2.
- **Forecast is indicative only.** The model was trained on strawberry shipments recorded with nine sensors. The Uno has one, so its reading is copied into all nine slots. The last training run reported MAE of about 3.1 C, RMSE of about 4.3 C and R2 of about 0.76 (`reports/metrics.json`). Compare against a simple "no change" baseline before trusting it.
- **Alerts never depend on the model.** They come only from the threshold rules in `backend/ingest.py`.
- **No authentication** on the dashboard.
- Only load a `.pkl` model you trained yourself, because joblib files can execute code when loaded.

## Security notes

- The server binds to `127.0.0.1` by default. Setting `COLDTRACE_HOST=0.0.0.0` exposes it to your network, and **there is no authentication**. Only do this on a trusted network or behind a VPN or authenticating reverse proxy.
- Anyone who can reach the server can trigger the test call.
- Public MQTT brokers are readable by anyone who knows the topic.
- RFID UIDs come from outside, so everything shown in the dashboard is HTML-escaped.

## Roadmap

Planned ideas for v2, not promises:

- Better temperature sensor (DHT22 or DS18B20)
- Authentication for the dashboard
- Multi-horizon forecasts (30 / 60 / 120 min) and trend features
- Support for multiple sensors per shipment

## License

Add a license here (for example MIT) and include a `LICENSE` file.
