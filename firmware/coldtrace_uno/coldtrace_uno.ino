/*
  ColdTrace - Uno prototype (v2 - UID matching moved to Python)

  Reads DHT11 (temp/humidity), ADXL345 (acceleration), RC522 (raw UID only).
  Prints everything as structured CSV-style lines over Serial.
  The Uno does NOT decide granted/denied anymore - it just reports the UID.
  coldtrace_dashboard.py owns the KNOWN_UIDS list and the granted/denied logic,
  so you can add/remove valid tags without re-flashing the board - just for
  demo convenience, since you said you're not building the full access-control
  path right now.

  LED behavior here is just "reader is working": any successful tag read
  blinks the green LED once. It is NOT the access decision - that's on the
  dashboard now.

  Libraries needed (install via Arduino Library Manager):
    - DHT sensor library (by Adafruit) + Adafruit Unified Sensor
    - Adafruit ADXL345
    - MFRC522 (by GithubCommunity / miguelbalboa)
*/

#include <DHT.h>
#include <Wire.h>
#include <Adafruit_Sensor.h>
#include <Adafruit_ADXL345_U.h>
#include <SPI.h>
#include <MFRC522.h>

// ---- Pin definitions ----
#define DHTPIN 2
#define DHTTYPE DHT11
#define RST_PIN 9
#define SS_PIN 10
#define LED_GREEN 7
#define LED_RED 8

DHT dht(DHTPIN, DHTTYPE);
Adafruit_ADXL345_Unified accel = Adafruit_ADXL345_Unified(12345);
MFRC522 rfid(SS_PIN, RST_PIN);

unsigned long lastSensorRead = 0;
const unsigned long SENSOR_INTERVAL_MS = 2000;

void setup() {
  Serial.begin(9600);
  while (!Serial) { ; }

  pinMode(LED_GREEN, OUTPUT);
  pinMode(LED_RED, OUTPUT);
  digitalWrite(LED_GREEN, LOW);
  digitalWrite(LED_RED, LOW);

  dht.begin();

  if (!accel.begin()) {
    Serial.println("ERR,ADXL345 not found - check wiring");
  } else {
    accel.setRange(ADXL345_RANGE_2_G);
  }

  SPI.begin();
  rfid.PCD_Init();

  Serial.println("READY,ColdTrace Uno prototype online");
}

void loop() {
  // --- Periodic sensor readings ---
  if (millis() - lastSensorRead >= SENSOR_INTERVAL_MS) {
    lastSensorRead = millis();
    readAndPrintDHT();
    readAndPrintAccel();
  }

  // --- RFID check (non-blocking poll) ---
  checkRFID();
}

void readAndPrintDHT() {
  float h = dht.readHumidity();
  float t = dht.readTemperature();

  if (isnan(h) || isnan(t)) {
    Serial.println("ERR,DHT11 read failed");
    return;
  }

  Serial.print("TEMP,");
  Serial.print(t);
  Serial.print(",");
  Serial.println(h);
}

void readAndPrintAccel() {
  sensors_event_t event;
  accel.getEvent(&event);

  Serial.print("ACCEL,");
  Serial.print(event.acceleration.x);
  Serial.print(",");
  Serial.print(event.acceleration.y);
  Serial.print(",");
  Serial.println(event.acceleration.z);
}

void checkRFID() {
  if (!rfid.PICC_IsNewCardPresent() || !rfid.PICC_ReadCardSerial()) {
    return;
  }

  String uidStr = uidToString(rfid.uid.uidByte, rfid.uid.size);

  // Report the raw UID only - Python decides granted/denied.
  Serial.print("UID,");
  Serial.println(uidStr);

  // Blink green just to confirm the reader physically saw a tag.
  // Not the access decision.
  digitalWrite(LED_GREEN, HIGH);
  delay(300);
  digitalWrite(LED_GREEN, LOW);

  rfid.PICC_HaltA();
  rfid.PCD_StopCrypto1();
}

String uidToString(byte *buffer, byte bufferSize) {
  String result = "";
  for (byte i = 0; i < bufferSize; i++) {
    if (buffer[i] < 0x10) result += "0";
    result += String(buffer[i], HEX);
    if (i < bufferSize - 1) result += ":";
  }
  result.toUpperCase();
  return result;
}
