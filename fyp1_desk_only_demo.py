import argparse
from datetime import date

from core.database import (
    add_event,
    find_employee_by_card,
    get_connection,
    init_database,
    latest_scanned_card,
)


DEFAULT_DEMO_UID = "04:AC:B9:02:D9:1E:90"
DEFAULT_DOOR_UNIT = "DOOR-01"
TRUE_VALUES = {"true", "1", "yes", "on"}
FALSE_VALUES = {"false", "0", "no", "off"}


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
        # ponytail: demo-only reset; for FYP2 use a separate test DB or reversible override flag.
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
    return True, f"Door access FALSE for {employee['name']} / {card_uid}. Now tap the desk dock; it should be denied."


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
    return True, f"Door access TRUE for {employee['name']} / {card_uid}. Now tap the desk dock; relay should turn on."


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

    state = "TRUE" if row["total"] else "FALSE"
    return True, f"Door access is {state} for {employee['name']} / {card_uid}"


def parse_command(parts):
    phrase = " ".join(part.strip().lower().replace("_", "-") for part in parts if part.strip())
    if phrase in {"before-door", "before door"}:
        return "set", False
    if phrase in {"after-door", "after door"}:
        return "set", True
    if phrase == "status":
        return "status", None

    prefix, _, state = phrase.rpartition(" ")
    prefix = prefix.replace("-", " ")
    if prefix in {"set door access", "door access"}:
        if state in TRUE_VALUES:
            return "set", True
        if state in FALSE_VALUES:
            return "set", False

    raise ValueError(
        "Use: status, before-door, after-door, or set door access true/false"
    )


def main():
    parser = argparse.ArgumentParser(description="FYP1 desk-only demo helper for SEIS-VAULT.")
    parser.add_argument(
        "command",
        nargs="+",
        help='status, before-door, after-door, or set door access "true"/"false".',
    )
    parser.add_argument(
        "--uid",
        help="Card UID to use. If omitted, the latest desk scan is used; if no scan exists, EMP001 demo UID is used.",
    )
    args = parser.parse_args()

    init_database()
    card_uid = resolve_uid(args.uid)

    try:
        action, value = parse_command(args.command)
    except ValueError as exc:
        parser.error(str(exc))

    if action == "status":
        ok, message = show_status(card_uid)
    elif value:
        ok, message = simulate_door_entry(card_uid)
    else:
        ok, message = clear_today_door_entry(card_uid)

    print(message)
    raise SystemExit(0 if ok else 1)


if __name__ == "__main__":
    main()
