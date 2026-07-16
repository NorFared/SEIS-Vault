import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from core.database import (
    add_event,
    close_desk_session,
    employee_has_door_entry_today,
    find_employee_by_card,
    open_desk_session,
)

HOST = "0.0.0.0"
PORT = 5000
_server_started = False


def handle_event(payload):
    event = payload.get("event")
    card_uid = payload.get("card_uid")
    unit_id = payload.get("unit_id", "")
    unit_type = payload.get("unit_type", "")

    if event == "door_tap":
        employee = find_employee_by_card(card_uid)
        if employee:
            add_event(
                "door_tap",
                employee,
                card_uid,
                unit_id,
                unit_type,
                "access_granted",
                True,
                "INFO",
                f"Door access granted for {employee['name']}",
            )
            return {"authorized": True, "action": "access_granted", "emp_name": employee["name"]}

        add_event(
            "door_tap",
            None,
            card_uid,
            unit_id,
            unit_type,
            "access_denied",
            False,
            "MEDIUM",
            "Door access denied: unregistered card",
        )
        return {"authorized": False, "action": "access_denied"}

    if event == "dock_tap":
        employee = find_employee_by_card(card_uid)
        if not employee:
            add_event(
                "dock_tap",
                None,
                card_uid,
                unit_id,
                unit_type,
                "relay_off",
                False,
                "MEDIUM",
                "Dock denied: unregistered card",
            )
            return {"authorized": False, "action": "relay_off", "reason": "unregistered_card"}

        if employee["desk_id"] != unit_id:
            add_event(
                "dock_tap",
                employee,
                card_uid,
                unit_id,
                unit_type,
                "relay_off",
                False,
                "MEDIUM",
                f"Dock denied: {employee['name']} assigned to {employee['desk_id']}, not {unit_id}",
            )
            return {"authorized": False, "action": "relay_off", "reason": "wrong_desk"}

        if not employee_has_door_entry_today(employee["id"], card_uid):
            add_event(
                "dock_tap",
                employee,
                card_uid,
                unit_id,
                unit_type,
                "relay_off",
                False,
                "HIGH",
                "Dock access without door entry - possible stolen card",
            )
            return {"authorized": False, "action": "relay_off", "reason": "no_door_entry"}

        open_desk_session(employee, unit_id, card_uid)
        add_event(
            "dock_tap",
            employee,
            card_uid,
            unit_id,
            unit_type,
            "relay_on",
            True,
            "INFO",
            f"Desk power activated for {employee['name']}",
        )
        return {"authorized": True, "action": "relay_on", "emp_name": employee["name"]}

    if event == "card_removed":
        session = close_desk_session(unit_id)
        employee = None
        card = card_uid
        name = "unknown user"
        if session:
            employee = {"id": session["employee_id"], "name": session["name"]}
            card = session["card_uid"]
            name = session["name"]
        add_event(
            "card_removed",
            employee,
            card,
            unit_id,
            unit_type or "desk",
            "relay_off",
            True,
            "INFO",
            f"Auto-lockout completed for {name}",
        )
        return {"authorized": True, "action": "relay_off"}

    add_event(
        event or "unknown",
        None,
        card_uid,
        unit_id,
        unit_type,
        "ignored",
        False,
        "LOW",
        "Unknown IoT event received",
    )
    return {"authorized": False, "action": "ignored", "reason": "unknown_event"}


class IoTRequestHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/api/health":
            self.send_json(200, {"status": "ok", "service": "SEIS-VAULT IoT listener"})
            return
        self.send_json(404, {"error": "not_found"})

    def do_POST(self):
        if self.path != "/api/event":
            self.send_json(404, {"error": "not_found"})
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            raw = self.rfile.read(length).decode("utf-8")
            payload = json.loads(raw or "{}")
            response = handle_event(payload)
            self.send_json(200, response)
        except Exception as exc:
            self.send_json(500, {"authorized": False, "action": "error", "error": str(exc)})

    def log_message(self, format, *args):
        return

    def send_json(self, status, body):
        encoded = json.dumps(body).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(encoded)))
        self.end_headers()
        self.wfile.write(encoded)


def start_iot_server():
    global _server_started
    if _server_started:
        return
    server = ThreadingHTTPServer((HOST, PORT), IoTRequestHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    _server_started = True
