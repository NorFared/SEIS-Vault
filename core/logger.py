import hashlib


def event_hash(event_type, emp_name, card_uid, unit_id, action, severity, created_at):
    forensic_line = "|".join(
        [
            event_type or "",
            emp_name or "",
            card_uid or "",
            unit_id or "",
            action or "",
            severity or "",
            created_at or "",
        ]
    )
    return hashlib.sha256(forensic_line.encode("utf-8")).hexdigest()
