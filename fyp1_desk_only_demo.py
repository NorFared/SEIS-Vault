import argparse
from datetime import date

from core.database import (
    add_event,
    find_employee_by_card,
    get_connection,
    init_database,
    latest_scanned_card,
)


DEFAULT_DEMO_UID = "04:A1:B2:C3:D4:55:80"
DEFAULT_DOOR_UNIT = "DOOR-01"


def resolve_uid(uid):
    if uid:
        return uid.strip().upper()

    scan = latest_scanned_card("desk")
    if scan and scan["card_uid"]:
        return scan["card_uid"].strip().upper()

    return DEFAULT_DEMO_UID


def clear_today_door_entry(card_uid):
    employee = find_employee_by_card(card_uid)
    if not employee:
        return False, f"Card {card_uid} is not registered. Register it in Create Card first."

    today = date.today().isoformat()
    with get_connection() as conn:
        conn.execute(
            """
            DELETE FROM events
            WHERE employee_id = ?
              AND UPPER(card_uid) = UPPER(?)
              AND event_type = 'door_tap'
              AND action = 'access_granted'
              AND authorized = 1
              AND DATE(created_at) = ?
            """,
            (employee["id"], card_uid, today),
        )

    add_event(
        "demo_reset",
        employee,
        card_uid,
        DEFAULT_DOOR_UNIT,
        "door",
        "door_entry_cleared",
        True,
        "INFO",
        f"FYP1 demo reset: cleared today's door-entry state for {employee['name']}",
    )
    return True, f"Before-door demo ready for {employee['name']}. Now tap the desk dock; it should be denied."


def simulate_door_entry(card_uid):
    employee = find_employee_by_card(card_uid)
    if not employee:
        return False, f"Card {card_uid} is not registered. Register it in Create Card first."

    add_event(
        "door_tap",
        employee,
        card_uid,
        DEFAULT_DOOR_UNIT,
        "door",
        "access_granted",
        True,
        "INFO",
        f"FYP1 demo: simulated door access granted for {employee['name']}",
    )
    return True, f"After-door demo ready for {employee['name']}. Now tap the desk dock; relay should turn on."


def show_status(card_uid):
    employee = find_employee_by_card(card_uid)
    if not employee:
        return False, f"Card {card_uid} is not registered. Register it in Create Card first."

    today = date.today().isoformat()
    with get_connection() as conn:
        row = conn.execute(
            """
            SELECT COUNT(*) AS total
            FROM events
            WHERE employee_id = ?
              AND UPPER(card_uid) = UPPER(?)
              AND event_type = 'door_tap'
              AND action = 'access_granted'
              AND authorized = 1
              AND DATE(created_at) = ?
            """,
            (employee["id"], card_uid, today),
        ).fetchone()

    state = "AFTER DOOR ENTRY" if row["total"] else "BEFORE DOOR ENTRY"
    return True, f"{employee['name']} / {card_uid}: {state}"


def main():
    parser = argparse.ArgumentParser(description="FYP1 desk-only demo helper for SEIS-VAULT.")
    parser.add_argument(
        "mode",
        choices=["before-door", "after-door", "status"],
        help="before-door clears today's door entry; after-door simulates a successful door tap; status shows current state.",
    )
    parser.add_argument(
        "--uid",
        help="Card UID to use. If omitted, the latest desk scan is used; if no scan exists, EMP001 demo UID is used.",
    )
    args = parser.parse_args()

    init_database()
    card_uid = resolve_uid(args.uid)

    if args.mode == "before-door":
        ok, message = clear_today_door_entry(card_uid)
    elif args.mode == "after-door":
        ok, message = simulate_door_entry(card_uid)
    else:
        ok, message = show_status(card_uid)

    print(message)
    raise SystemExit(0 if ok else 1)


if __name__ == "__main__":
    main()
