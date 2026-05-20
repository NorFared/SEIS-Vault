import os

try:
    from Crypto.Random import get_random_bytes
except ImportError:
    get_random_bytes = os.urandom

KEY_DIR = "database"
ENC1_PATH = os.path.join(KEY_DIR, "enc1_door.key")
ENC2_PATH = os.path.join(KEY_DIR, "enc2_dock.key")


def ensure_keys():
    os.makedirs(KEY_DIR, exist_ok=True)
    for path in (ENC1_PATH, ENC2_PATH):
        if not os.path.exists(path):
            with open(path, "wb") as handle:
                handle.write(get_random_bytes(16))


def load_key(path):
    ensure_keys()
    with open(path, "rb") as handle:
        return handle.read()
