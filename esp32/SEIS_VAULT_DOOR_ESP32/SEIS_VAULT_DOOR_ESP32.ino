#include <Wire.h>
#include <WiFi.h>
#include <HTTPClient.h>
#include <ArduinoJson.h>
#include <Adafruit_PN532.h>

#define SDA_PIN 21
#define SCL_PIN 22
#define PN532_IRQ_PIN 4
#define PN532_RESET_PIN 5

const char* WIFI_SSID = "YOUR_WIFI_NAME";
const char* WIFI_PASSWORD = "YOUR_WIFI_PASSWORD";
#define SERVER_URL "http://192.168.x.x:5000/api/event"

Adafruit_PN532 doorNFC(PN532_IRQ_PIN, PN532_RESET_PIN, &Wire);

const unsigned long READ_COOLDOWN_MS = 1800;
unsigned long lastDoorRead = 0;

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
  requestDoc["card_uid"] = cardUID;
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
  bool found = doorNFC.readPassiveTargetID(PN532_MIFARE_ISO14443A, uid, &uidLen, 100);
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
  Serial.print("Door ESP32 IP: ");
  Serial.println(WiFi.localIP());
}

void setupPN532() {
  doorNFC.begin();
  uint32_t versiondata = doorNFC.getFirmwareVersion();
  if (!versiondata) {
    Serial.println("Door PN532 not found. Check I2C wiring, IRQ GPIO4, RESET GPIO5.");
    return;
  }
  doorNFC.SAMConfig();
  Serial.println("Door PN532 ready");
}

void setup() {
  Serial.begin(115200);
  delay(800);

  Wire.begin(SDA_PIN, SCL_PIN);
  connectWiFi();
  setupPN532();

  Serial.println("SEIS-VAULT Door ESP32 started");
}

void loop() {
  unsigned long now = millis();
  if (now - lastDoorRead < READ_COOLDOWN_MS) return;

  String uid;
  if (!readCard(uid)) return;

  lastDoorRead = now;
  Serial.print("Door card detected: ");
  Serial.println(uid);

  StaticJsonDocument<384> response = sendEvent("door_tap", uid, "DOOR-01", "door");
  bool authorized = response["authorized"] | false;
  const char* action = response["action"] | "";

  if (authorized && String(action) == "access_granted") {
    const char* empName = response["emp_name"] | "Employee";
    Serial.print("Welcome ");
    Serial.println(empName);
    Serial.println("DOOR GRANTED");
  } else {
    Serial.println("DOOR DENIED");
  }
}
