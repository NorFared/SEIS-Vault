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

## Security Rule

Desk power only activates when:

1. The card UID matches the employee assigned to that desk.
2. A successful door entry exists for that employee today.

If a valid card is placed on the desk dock without a door entry today, the app logs a HIGH severity alert:

```text
Dock access without door entry - possible stolen card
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
