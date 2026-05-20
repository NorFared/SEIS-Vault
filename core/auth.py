from datetime import datetime
import hashlib
import hmac
import os

try:
    import bcrypt
except ImportError:
    bcrypt = None

from core.database import get_connection


def _hash_password(password):
    if bcrypt is not None:
        return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt())
    salt = os.urandom(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 120000)
    return b"pbkdf2$" + salt.hex().encode("ascii") + b"$" + digest.hex().encode("ascii")


def _check_password(password, stored):
    if isinstance(stored, str):
        stored = stored.encode("utf-8")
    if stored.startswith(b"pbkdf2$"):
        _prefix, salt_hex, digest_hex = stored.split(b"$", 2)
        salt = bytes.fromhex(salt_hex.decode("ascii"))
        expected = bytes.fromhex(digest_hex.decode("ascii"))
        actual = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 120000)
        return hmac.compare_digest(actual, expected)
    if bcrypt is None:
        return False
    return bcrypt.checkpw(password.encode("utf-8"), stored)


def user_exists(username):
    with get_connection() as conn:
        return conn.execute("SELECT 1 FROM users WHERE username = ?", (username,)).fetchone() is not None


def create_user(username, password, role):
    password_hash = _hash_password(password)
    with get_connection() as conn:
        conn.execute(
            "INSERT INTO users (username, password_hash, role, created_at) VALUES (?, ?, ?, ?)",
            (username, password_hash, role, datetime.now().isoformat(timespec="seconds")),
        )


def authenticate(username, password):
    with get_connection() as conn:
        row = conn.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()
    if not row:
        return None
    if _check_password(password, row["password_hash"]):
        return {"id": row["id"], "username": row["username"], "role": row["role"]}
    return None
