#include <Wire.h>
#include <WiFi.h>
#include <HTTPClient.h>
#include <ArduinoJson.h>
#include <Adafruit_PN532.h>

#define SDA_PIN 21
#define SCL_PIN 22
#define RELAY_CH1_PIN 27
#define RELAY_CH2_PIN 14
#define RELAY_CH3_PIN 12
#define RELAY_CH4_PIN 13
#define PN532_IRQ_PIN 4
#define PN532_RESET_PIN 5
#define RELAY_ON_LEVEL HIGH
#define RELAY_OFF_LEVEL LOW
#define RUN_RELAY_SELF_TEST false
#define FORCE_RELAY_OFF_ONLY false

const char* WIFI_SSID = "YOUR_WIFI_NAME";
const char* WIFI_PASSWORD = "YOUR_WIFI_PASSWORD";
#define SERVER_URL "http://192.168.x.x:5000/api/event"

Adafruit_PN532 deskNFC(PN532_IRQ_PIN, PN532_RESET_PIN, &Wire);

const unsigned long LOCKOUT_MS = 30000;
const unsigned long PRESENCE_TIMEOUT_MS = 8000; // ponytail: debounce noisy PN532 reads; tune lower if the reader becomes stable.

unsigned long lastDeskSeen = 0;
unsigned long cardRemovedTime = 0;
unsigned long lastCountdownPrint = 0;

bool deskCardPresent = false;
bool relayOn = false;
bool countdownActive = false;
String activeDeskUID = "";

void setRelay(int pin, bool enabled) {
  digitalWrite(pin, enabled ? RELAY_ON_LEVEL : RELAY_OFF_LEVEL);
}

bool setRelayChannel(int channel, bool enabled) {
  if (channel == 1) setRelay(RELAY_CH1_PIN, enabled);
  else if (channel == 2) setRelay(RELAY_CH2_PIN, enabled);
  else if (channel == 3) setRelay(RELAY_CH3_PIN, enabled);
  else if (channel == 4) setRelay(RELAY_CH4_PIN, enabled);
  else return false;
  return true;
}

void setDeskPower(bool enabled) {
  setRelay(RELAY_CH1_PIN, enabled);
  setRelay(RELAY_CH2_PIN, enabled);
  relayOn = enabled;
}

void disableUnusedRelays() {
  setRelay(RELAY_CH3_PIN, false);
  setRelay(RELAY_CH4_PIN, false);
}

void handleSerialCommand(String command) {
  command.trim();
  command.toUpperCase();
  if (command.length() == 0) return;

  if (command.startsWith("RELAY ")) {
    command = command.substring(6);
    command.trim();
  }

  if (command == "ALL OFF") {
    setDeskPower(false);
    disableUnusedRelays();
    Serial.println("RELAY TEST: ALL OFF");
    return;
  }

  if (command.startsWith("CH")) {
    command = command.substring(2);
    command.trim();
  }

  int separator = command.indexOf(' ');
  if (separator < 0) {
    Serial.print("Unknown serial command: ");
    Serial.println(command);
    return;
  }

  int channel = command.substring(0, separator).toInt();
  String action = command.substring(separator + 1);
  action.trim();

  if (action != "ON" && action != "OFF") {
    Serial.print("Unknown relay action: ");
    Serial.println(action);
    return;
  }

  if (!setRelayChannel(channel, action == "ON")) {
    Serial.print("Unknown relay channel: ");
    Serial.println(channel);
    return;
  }

  if (channel == 1 || channel == 2) {
    relayOn = digitalRead(RELAY_CH1_PIN) == RELAY_ON_LEVEL || digitalRead(RELAY_CH2_PIN) == RELAY_ON_LEVEL;
  }

  Serial.print("RELAY TEST: CH");
  Serial.print(channel);
  Serial.print(" ");
  Serial.println(action);
}

void pollSerialCommands() {
  while (Serial.available()) {
    handleSerialCommand(Serial.readStringUntil('\n'));
  }
}

void runRelaySelfTest() {
  if (!RUN_RELAY_SELF_TEST) return;

  Serial.println("Relay self-test: OFF");
  setDeskPower(false);
  disableUnusedRelays();
  delay(2500);

  Serial.println("Relay self-test: CH1 ON");
  setRelay(RELAY_CH1_PIN, true);
  setRelay(RELAY_CH2_PIN, false);
  delay(2500);

  Serial.println("Relay self-test: OFF");
  setDeskPower(false);
  delay(1500);

  Serial.println("Relay self-test: CH2 ON");
  setRelay(RELAY_CH1_PIN, false);
  setRelay(RELAY_CH2_PIN, true);
  delay(2500);

  Serial.println("Relay self-test: OFF");
  setDeskPower(false);
  delay(1500);

  Serial.println("Relay self-test: CH1+CH2 ON");
  setDeskPower(true);
  delay(2500);

  Serial.println("Relay self-test: COMPLETE - OFF");
  setDeskPower(false);
}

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
    Serial.println("WiFi disconnected - reconnecting before event");
    connectWiFi();
    if (WiFi.status() != WL_CONNECTED) {
      Serial.println("WiFi disconnected - event not sent");
      return responseDoc;
    }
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
  WiFi.mode(WIFI_STA);
  WiFi.setSleep(false);
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
  unsigned long startedAt = millis();
  while (WiFi.status() != WL_CONNECTED && millis() - startedAt < 15000) {
    pollSerialCommands();
    delay(500);
    Serial.print(".");
  }
  if (WiFi.status() != WL_CONNECTED) {
    Serial.println();
    Serial.println("WiFi connect timeout - relay test still available, dock auth needs WiFi");
    return;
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

  pinMode(RELAY_CH1_PIN, OUTPUT);
  pinMode(RELAY_CH2_PIN, OUTPUT);
  pinMode(RELAY_CH3_PIN, OUTPUT);
  pinMode(RELAY_CH4_PIN, OUTPUT);
  setDeskPower(false);
  disableUnusedRelays();
  runRelaySelfTest();

  if (FORCE_RELAY_OFF_ONLY) {
    Serial.println("FORCE RELAY OFF ONLY MODE - socket should stay OFF");
    return;
  }

  Wire.begin(SDA_PIN, SCL_PIN);
  setupPN532();
  connectWiFi();

  Serial.println("SEIS-VAULT Dock Desk ESP32 started");
}

void loop() {
  pollSerialCommands();

  unsigned long now = millis();
  String uid;

  if (FORCE_RELAY_OFF_ONLY) {
    setDeskPower(false);
    disableUnusedRelays();
    delay(200);
    return;
  }

  if (readCard(uid)) {
    if (countdownActive) {
      if (uid == activeDeskUID) {
        countdownActive = false;
        deskCardPresent = true;
        lastDeskSeen = now;
        setDeskPower(true);
        Serial.println("Card returned - auto-lock cancelled");
      } else {
        Serial.println("Different card ignored - auto-lock countdown active");
      }
    } else if (!deskCardPresent || uid != activeDeskUID) {
      lastDeskSeen = now;
      deskCardPresent = true;
      activeDeskUID = uid;

      Serial.print("Desk card detected: ");
      Serial.println(uid);

      StaticJsonDocument<384> response = sendEvent("dock_tap", uid, "DESK-01", "desk");
      bool authorized = response["authorized"] | false;
      const char* action = response["action"] | "";
      const char* reason = response["reason"] | "";

      if (authorized && String(action) == "relay_on") {
        setDeskPower(true);
        Serial.println("DESK AUTHORIZED - RELAY ON");
      } else {
        setDeskPower(false);
        Serial.print("DESK DENIED - ");
        Serial.println(reason);
      }
    } else {
      lastDeskSeen = now;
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
    String removedUID = activeDeskUID;
    setDeskPower(false);
    activeDeskUID = "";
    Serial.println("AUTO-LOCK COMPLETE - RELAY OFF");
    sendEvent("card_removed", removedUID, "DESK-01", "desk");
  }
}
