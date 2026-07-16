import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, date

DB_PATH = os.path.join("database", "seis_vault.db")


@contextmanager
def get_connection():
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    conn = sqlite3.connect(DB_PATH, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_database():
    with get_connection() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE NOT NULL,
                password_hash BLOB NOT NULL,
                role TEXT NOT NULL,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS employees (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                emp_code TEXT UNIQUE NOT NULL,
                name TEXT NOT NULL,
                department TEXT NOT NULL,
                card_uid TEXT UNIQUE NOT NULL,
                desk_id TEXT UNIQUE NOT NULL,
                status TEXT NOT NULL DEFAULT 'active',
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                event_type TEXT NOT NULL,
                employee_id INTEGER,
                emp_name TEXT,
                card_uid TEXT,
                unit_id TEXT,
                unit_type TEXT,
                action TEXT,
                authorized INTEGER NOT NULL DEFAULT 0,
                severity TEXT NOT NULL DEFAULT 'INFO',
                message TEXT NOT NULL,
                hash TEXT NOT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY(employee_id) REFERENCES employees(id)
            );

            CREATE TABLE IF NOT EXISTS desk_sessions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                employee_id INTEGER NOT NULL,
                desk_id TEXT NOT NULL,
                card_uid TEXT NOT NULL,
                started_at TEXT NOT NULL,
                ended_at TEXT,
                status TEXT NOT NULL,
                FOREIGN KEY(employee_id) REFERENCES employees(id)
            );
            """
        )
    seed_defaults()


def seed_defaults():
    from core.auth import create_user, user_exists

    defaults = [
        ("admin", "Admin@123", "admin"),
        ("security", "Security@123", "security"),
        ("it_staff", "IT@123456", "it_staff"),
    ]
    for username, password, role in defaults:
        if not user_exists(username):
            create_user(username, password, role)

    with get_connection() as conn:
        existing = conn.execute("SELECT COUNT(*) AS total FROM employees").fetchone()["total"]
        if existing == 0:
            now = datetime.now().isoformat(timespec="seconds")
            conn.executemany(
                """
                INSERT INTO employees (emp_code, name, department, card_uid, desk_id, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                [
                    ("EMP001", "Ahmad", "SOC", "04:AC:B9:02:D9:1E:90", "DESK-01", now),
                    ("EMP002", "Nur Aisyah", "IT", "04:11:22:33:44:55:66", "DESK-02", now),
                ],
            )


def find_employee_by_card(card_uid):
    if not card_uid:
        return None
    with get_connection() as conn:
        return conn.execute(
            "SELECT * FROM employees WHERE UPPER(card_uid) = UPPER(?) AND status = 'active'",
            (card_uid,),
        ).fetchone()


def find_employee_by_code(emp_code):
    if not emp_code:
        return None
    with get_connection() as conn:
        return conn.execute(
            "SELECT * FROM employees WHERE UPPER(emp_code) = UPPER(?)",
            (emp_code,),
        ).fetchone()


def latest_scanned_card(unit_type="desk"):
    with get_connection() as conn:
        return conn.execute(
            """
            SELECT card_uid, unit_id, unit_type, created_at
            FROM events
            WHERE card_uid IS NOT NULL
              AND card_uid != ''
              AND (? = '' OR unit_type = ?)
            ORDER BY created_at DESC, id DESC
            LIMIT 1
            """,
            (unit_type, unit_type),
        ).fetchone()


def create_or_update_employee_card(emp_code, name, department, desk_id, card_uid, replace_existing_desk=False):
    emp_code = emp_code.strip().upper()
    name = name.strip()
    department = department.strip().upper()
    desk_id = desk_id.strip().upper()
    card_uid = card_uid.strip().upper()

    if not all([emp_code, name, department, desk_id, card_uid]):
        return False, "All fields are required"

    now = datetime.now().isoformat(timespec="seconds")
    with get_connection() as conn:
        existing_card = conn.execute(
            "SELECT * FROM employees WHERE UPPER(card_uid) = UPPER(?) AND UPPER(emp_code) != UPPER(?)",
            (card_uid, emp_code),
        ).fetchone()
        if existing_card:
            return False, f"Card already assigned to {existing_card['name']}"

        existing_desk = conn.execute(
            "SELECT * FROM employees WHERE UPPER(desk_id) = UPPER(?) AND UPPER(emp_code) != UPPER(?)",
            (desk_id, emp_code),
        ).fetchone()
        if existing_desk and not replace_existing_desk:
            return False, f"Desk already assigned to {existing_desk['name']}"

        existing_emp = conn.execute(
            "SELECT * FROM employees WHERE UPPER(emp_code) = UPPER(?)",
            (emp_code,),
        ).fetchone()
        if existing_desk and not existing_emp:
            conn.execute(
                """
                UPDATE employees
                SET emp_code = ?, name = ?, department = ?, card_uid = ?, status = 'active'
                WHERE id = ?
                """,
                (emp_code, name, department, card_uid, existing_desk["id"]),
            )
        elif existing_emp:
            conn.execute(
                """
                UPDATE employees
                SET name = ?, department = ?, desk_id = ?, card_uid = ?, status = 'active'
                WHERE id = ?
                """,
                (name, department, desk_id, card_uid, existing_emp["id"]),
            )
        else:
            conn.execute(
                """
                INSERT INTO employees (emp_code, name, department, card_uid, desk_id, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (emp_code, name, department, card_uid, desk_id, now),
            )
    add_event(
        "card_create",
        {"id": find_employee_by_code(emp_code)["id"], "name": name},
        card_uid,
        desk_id,
        "soc",
        "eid_created",
        True,
        "INFO",
        f"EID card created for {name} ({emp_code})",
    )
    return True, "created"


def write_eid_card(emp_code, name, department, desk_id, card_uid, replace_existing_desk=False):
    return create_or_update_employee_card(
        emp_code,
        name,
        department,
        desk_id,
        card_uid,
        replace_existing_desk=replace_existing_desk,
    )


def erase_eid_card(card_uid):
    card_uid = (card_uid or "").strip().upper()
    if not card_uid:
        return False, "Erase failed: no card UID selected."

    now = datetime.now().isoformat(timespec="seconds")
    archive_suffix = datetime.now().strftime("%Y%m%d%H%M%S")
    try:
        with get_connection() as conn:
            employee = conn.execute(
                "SELECT * FROM employees WHERE UPPER(card_uid) = UPPER(?) AND status = 'active'",
                (card_uid,),
            ).fetchone()
            if not employee:
                return False, "Erase failed: card already empty."

            conn.execute(
                "UPDATE desk_sessions SET ended_at = ?, status = 'closed' WHERE employee_id = ? AND status = 'active'",
                (now, employee["id"]),
            )
            conn.execute(
                """
                UPDATE employees
                SET card_uid = ?, desk_id = ?, status = 'inactive'
                WHERE id = ?
                """,
                (
                    f"ERASED:{card_uid}:{archive_suffix}",
                    f"ERASED:{employee['desk_id']}:{archive_suffix}",
                    employee["id"],
                ),
            )
    except Exception:
        name = employee["name"] if "employee" in locals() and employee else "Card"
        return False, f"{name} card failed to erase."

    add_event(
        "card_erase",
        employee,
        card_uid,
        employee["desk_id"],
        "soc",
        "eid_erased",
        True,
        "INFO",
        f"EID card erased for {employee['name']} ({employee['emp_code']})",
    )
    return True, "Erase Successful, Card Empty"


def eid_card_details(card_uid):
    employee = find_employee_by_card(card_uid)
    if not employee:
        return None
    add_event(
        "card_read",
        employee,
        card_uid,
        employee["desk_id"],
        "soc",
        "eid_read",
        True,
        "INFO",
        f"EID card read for {employee['name']} ({employee['emp_code']})",
    )
    return {
        "Card Type": "MIFARE DESFire EV3",
        "FYP1 Mode": "UID-linked SOC EID record",
        "Name": employee["name"],
        "Employee ID": employee["emp_code"],
        "Department": employee["department"],
        "Desk ID": employee["desk_id"],
        "Card UID": employee["card_uid"],
        "Status": employee["status"],
        "Created At": employee["created_at"],
    }


def employee_has_door_entry_today(employee_id, card_uid):
    today = date.today().isoformat()
    with get_connection() as conn:
        row = conn.execute(
            """
            SELECT 1 FROM events
            WHERE employee_id = ?
              AND UPPER(card_uid) = UPPER(?)
              AND event_type = 'door_tap'
              AND action = 'access_granted'
              AND authorized = 1
              AND DATE(created_at) = ?
            LIMIT 1
            """,
            (employee_id, card_uid, today),
        ).fetchone()
        return row is not None


def add_event(event_type, employee, card_uid, unit_id, unit_type, action, authorized, severity, message):
    from core.logger import event_hash

    now = datetime.now().isoformat(timespec="seconds")
    employee_id = employee["id"] if employee else None
    emp_name = employee["name"] if employee else None
    digest = event_hash(event_type, emp_name, card_uid, unit_id, action, severity, now)
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO events (
                event_type, employee_id, emp_name, card_uid, unit_id, unit_type,
                action, authorized, severity, message, hash, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                event_type,
                employee_id,
                emp_name,
                card_uid,
                unit_id,
                unit_type,
                action,
                1 if authorized else 0,
                severity,
                message,
                digest,
                now,
            ),
        )


def open_desk_session(employee, unit_id, card_uid):
    now = datetime.now().isoformat(timespec="seconds")
    with get_connection() as conn:
        conn.execute(
            "UPDATE desk_sessions SET ended_at = ?, status = 'closed' WHERE desk_id = ? AND status = 'active'",
            (now, unit_id),
        )
        conn.execute(
            """
            INSERT INTO desk_sessions (employee_id, desk_id, card_uid, started_at, status)
            VALUES (?, ?, ?, ?, 'active')
            """,
            (employee["id"], unit_id, card_uid, now),
        )


def close_desk_session(unit_id):
    now = datetime.now().isoformat(timespec="seconds")
    with get_connection() as conn:
        row = conn.execute(
            """
            SELECT ds.*, e.name
            FROM desk_sessions ds
            JOIN employees e ON e.id = ds.employee_id
            WHERE ds.desk_id = ? AND ds.status = 'active'
            ORDER BY ds.started_at DESC
            LIMIT 1
            """,
            (unit_id,),
        ).fetchone()
        conn.execute(
            "UPDATE desk_sessions SET ended_at = ?, status = 'closed' WHERE desk_id = ? AND status = 'active'",
            (now, unit_id),
        )
        return row


def recent_events(limit=80):
    with get_connection() as conn:
        return conn.execute(
            "SELECT * FROM events ORDER BY created_at DESC, id DESC LIMIT ?",
            (limit,),
        ).fetchall()


def active_sessions():
    with get_connection() as conn:
        return conn.execute(
            """
            SELECT ds.*, e.name, e.department
            FROM desk_sessions ds
            JOIN employees e ON e.id = ds.employee_id
            WHERE ds.status = 'active'
            ORDER BY ds.started_at DESC
            """
        ).fetchall()


def dashboard_counts():
    today = date.today().isoformat()
    with get_connection() as conn:
        row = conn.execute(
            """
            SELECT
              SUM(CASE WHEN authorized = 1 AND DATE(created_at) = ? THEN 1 ELSE 0 END) AS authorized_today,
              SUM(CASE WHEN authorized = 0 AND DATE(created_at) = ? THEN 1 ELSE 0 END) AS denied_today,
              SUM(CASE WHEN severity = 'HIGH' AND DATE(created_at) = ? THEN 1 ELSE 0 END) AS high_alerts,
              (SELECT COUNT(*) FROM desk_sessions WHERE status = 'active') AS active_desks
            FROM events
            """,
            (today, today, today),
        ).fetchone()
        return {key: row[key] or 0 for key in row.keys()}
