#include <Wire.h>
#include <WiFi.h>
#include <HTTPClient.h>
#include <ArduinoJson.h>
#include <Adafruit_PN532.h>

#define SDA_PIN 21
#define SCL_PIN 22
#define RELAY_DESK_PIN 13
#define PN532_IRQ_PIN 4
#define PN532_RESET_PIN 5

const char* WIFI_SSID = "nohh";
const char* WIFI_PASSWORD = "A1c56456b";
#define SERVER_URL "http://192.168.68.101:5000/api/event"

Adafruit_PN532 deskNFC(PN532_IRQ_PIN, PN532_RESET_PIN, &Wire);

const unsigned long LOCKOUT_MS = 30000;
const unsigned long READ_COOLDOWN_MS = 1800;
const unsigned long PRESENCE_TIMEOUT_MS = 2500;

unsigned long lastDeskRead = 0;
unsigned long lastDeskSeen = 0;
unsigned long cardRemovedTime = 0;
unsigned long lastCountdownPrint = 0;

bool deskCardPresent = false;
bool relayOn = false;
bool countdownActive = false;
String activeDeskUID = "";

String uidToHex(uint8_t* uid, uint8_t len) {
  String result = "";
  for (uint8_t i = 0; i < len; i++) {
    if (uid[i] < 0x10) result += "0";
    result += String(uid[i], HEX);
    if (i < len - 1) result += ":";
  }
  result.toUpperCase();
  return result;
}

StaticJsonDocument<384> sendEvent(String event, String cardUID, String unitId, String unitType) {
  StaticJsonDocument<384> responseDoc;
  responseDoc["authorized"] = false;
  responseDoc["action"] = "network_error";

  if (WiFi.status() != WL_CONNECTED) {
    Serial.println("WiFi disconnected - event not sent");
    return responseDoc;
  }

  HTTPClient http;
  http.begin(SERVER_URL);
  http.addHeader("Content-Type", "application/json");

  StaticJsonDocument<256> requestDoc;
  requestDoc["event"] = event;
  if (cardUID.length() > 0) requestDoc["card_uid"] = cardUID;
  requestDoc["unit_id"] = unitId;
  requestDoc["unit_type"] = unitType;

  String body;
  serializeJson(requestDoc, body);
  Serial.print("POST ");
  Serial.println(body);

  int httpCode = http.POST(body);
  if (httpCode == 200) {
    String response = http.getString();
    DeserializationError error = deserializeJson(responseDoc, response);
    if (error) {
      responseDoc["authorized"] = false;
      responseDoc["action"] = "json_error";
      Serial.println("Server JSON parse failed");
    } else {
      Serial.print("SERVER ");
      Serial.println(response);
    }
  } else {
    Serial.print("HTTP error: ");
    Serial.println(httpCode);
  }

  http.end();
  return responseDoc;
}

bool readCard(String& uidText) {
  uint8_t uid[7];
  uint8_t uidLen = 0;
  bool found = deskNFC.readPassiveTargetID(PN532_MIFARE_ISO14443A, uid, &uidLen, 100);
  if (!found) return false;
  uidText = uidToHex(uid, uidLen);
  return true;
}

void connectWiFi() {
  Serial.print("Connecting to WiFi");
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
  while (WiFi.status() != WL_CONNECTED) {
    delay(500);
    Serial.print(".");
  }
  Serial.println();
  Serial.print("Dock Desk ESP32 IP: ");
  Serial.println(WiFi.localIP());
}

void setupPN532() {
  deskNFC.begin();
  uint32_t versiondata = deskNFC.getFirmwareVersion();
  if (!versiondata) {
    Serial.println("Desk PN532 not found. Check I2C wiring, IRQ GPIO4, RESET GPIO5.");
    return;
  }
  deskNFC.SAMConfig();
  Serial.println("Desk PN532 ready");
}

void setup() {
  Serial.begin(115200);
  delay(800);

  pinMode(RELAY_DESK_PIN, OUTPUT);
  digitalWrite(RELAY_DESK_PIN, HIGH);

  Wire.begin(SDA_PIN, SCL_PIN);
  connectWiFi();
  setupPN532();

  Serial.println("SEIS-VAULT Dock Desk ESP32 started");
}

void loop() {
  unsigned long now = millis();
  String uid;

  if (readCard(uid)) {
    lastDeskSeen = now;

    if (countdownActive) {
      countdownActive = false;
      Serial.println("Card returned - auto-lock cancelled");
    }

    if (!deskCardPresent || uid != activeDeskUID || now - lastDeskRead > READ_COOLDOWN_MS) {
      deskCardPresent = true;
      activeDeskUID = uid;
      lastDeskRead = now;

      Serial.print("Desk card detected: ");
      Serial.println(uid);

      StaticJsonDocument<384> response = sendEvent("dock_tap", uid, "DESK-01", "desk");
      bool authorized = response["authorized"] | false;
      const char* action = response["action"] | "";
      const char* reason = response["reason"] | "";

      if (authorized && String(action) == "relay_on") {
        digitalWrite(RELAY_DESK_PIN, LOW);
        relayOn = true;
        Serial.println("DESK AUTHORIZED - RELAY ON");
      } else {
        digitalWrite(RELAY_DESK_PIN, HIGH);
        relayOn = false;
        Serial.print("DESK DENIED - ");
        Serial.println(reason);
      }
    }
  }

  if (deskCardPresent && !countdownActive && now - lastDeskSeen > PRESENCE_TIMEOUT_MS) {
    deskCardPresent = false;
    cardRemovedTime = now;
    lastCountdownPrint = now;
    countdownActive = true;
    Serial.println("Card removed - auto-lock in 30s...");
  }

  if (!countdownActive) return;

  unsigned long elapsed = now - cardRemovedTime;
  if (now - lastCountdownPrint >= 5000 && elapsed < LOCKOUT_MS) {
    lastCountdownPrint = now;
    unsigned long remaining = (LOCKOUT_MS - elapsed) / 1000;
    Serial.print("Auto-lock in ");
    Serial.print(remaining);
    Serial.println("s...");
  }

  if (elapsed >= LOCKOUT_MS) {
    countdownActive = false;
    StaticJsonDocument<384> response = sendEvent("card_removed", activeDeskUID, "DESK-01", "desk");
    const char* action = response["action"] | "";
    if (String(action) == "relay_off") {
      digitalWrite(RELAY_DESK_PIN, HIGH);
      relayOn = false;
      activeDeskUID = "";
      Serial.println("AUTO-LOCK COMPLETE - RELAY OFF");
    }
  }
}
