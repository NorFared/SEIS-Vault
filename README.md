# SEIS-VAULT SOC Application

SEIS-VAULT is a SOC desktop dashboard and IoT listener for the ESP32 + PN532 smart employee identification security system.

## Run

```powershell
pip install -r requirements.txt
python main.py
```

Default logins:

- `admin` / `Admin@123`
- `security` / `Security@123`
- `it_staff` / `IT@123456`

The IoT listener starts automatically on:

```text
http://0.0.0.0:5000/api/event
```

## ESP32 Flash Files

For a two-ESP32 setup, flash these separately:

- Door reader ESP32: `esp32/SEIS_VAULT_DOOR_ESP32/SEIS_VAULT_DOOR_ESP32.ino`
- Dock desk ESP32: `esp32/SEIS_VAULT_DOCK_DESK_ESP32/SEIS_VAULT_DOCK_DESK_ESP32.ino`

The Adafruit PN532 library uses IRQ and RESET pins for I2C mode. For each ESP32, wire the PN532 like this:

- PN532 VCC -> ESP32 3.3V
- PN532 GND -> ESP32 GND
- PN532 SDA -> ESP32 GPIO21
- PN532 SCL -> ESP32 GPIO22
- PN532 IRQ -> ESP32 GPIO4
- PN532 RST / RESET / RSTPDN -> ESP32 GPIO5

The older combined sketch is still available at `esp32/SEIS_VAULT_ESP32/SEIS_VAULT_ESP32.ino` if you ever want one ESP32 to handle both readers.

Set each ESP32 sketch `SERVER_URL` to your laptop IP address, for example:

```cpp
#define SERVER_URL "http://192.168.1.20:5000/api/event"
```

Also update the sketch WiFi values before flashing:

```cpp
const char* WIFI_SSID = "YOUR_WIFI_NAME";
const char* WIFI_PASSWORD = "YOUR_WIFI_PASSWORD";
```

## Current Hardware Readiness

The desk dock setup is ready for the FYP1 prototype demo after you update WiFi and `SERVER_URL`:

- ESP32 + PN532 reads the card UID.
- ESP32 posts `dock_tap` events to the laptop SOC app.
- The SOC app checks assigned desk and prior door entry.
- The desk relay turns on only when authorization succeeds.
- When the card is removed, the relay turns off after 30 seconds.

The door ESP32 sketch is also prepared for a second ESP32 + PN532 setup, but physical door lock relay control is still treated as FYP2/final hardware work.

## Security Rule

Desk power only activates when:

1. The card UID matches the employee assigned to that desk.
2. A successful door entry exists for that employee today.

If a valid card is placed on the desk dock without a door entry today, the app logs a HIGH severity alert:

```text
Dock access without door entry - possible stolen card
```

## FYP1 Desk-Only Demo

Use this when you only have the desk ESP32 + PN532 + relay hardware. The desk hardware stays real; the door entry is simulated from the laptop.

1. Start the SOC app:

```powershell
python main.py
```

2. Flash and run the desk sketch:

```text
esp32/SEIS_VAULT_DOCK_DESK_ESP32/SEIS_VAULT_DOCK_DESK_ESP32.ino
```

3. Register your card in `Create Card`. Use `DESK-01` as the desk ID if your sketch still sends `DESK-01`.

4. Prepare the “before door entry” case:

```powershell
python fyp1_desk_only_demo.py before-door
```

5. Tap the card on the desk dock. Expected result: desk access is denied, relay stays off, and the dashboard shows an alert for no door entry.

6. Prepare the “after door entry” case:

```powershell
python fyp1_desk_only_demo.py after-door
```

7. Tap the same card on the desk dock again. Expected result: desk access is authorized and the relay turns on.

8. Remove the card from the dock. Expected result: after 30 seconds, the relay turns off and the dashboard records card removal / auto-lockout.

To check the current demo state:

```powershell
python fyp1_desk_only_demo.py status
```

If you want to use a specific card UID instead of the latest scanned desk card:

```powershell
python fyp1_desk_only_demo.py after-door --uid 04:A1:B2:C3:D4:55:80
```

## Create Card Workflow

1. Start the app and log in as SOC/admin.
2. Open `Create Card` from the left navigation bar.
3. Fill in Name, ID, Department, and DeskID.
4. Place the MIFARE DESFire EV3 card on the SOC desk dock so the ESP32 sends the card UID.
5. Press `Use Latest Scan`, then press `Upload`.
6. Use `Read EID Card` to display the registered EID data for the scanned card.

Current FYP behavior: the PN532/ESP32 reads the DESFire card UID and the desktop app registers the employee EID record in the database. True DESFire memory writing needs a DESFire file/application write implementation and card keys.

## Test Event

```powershell
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:5000/api/event -ContentType "application/json" -Body '{"event":"door_tap","card_uid":"04:A1:B2:C3:D4:55:80","unit_id":"DOOR-01","unit_type":"door"}'
```
