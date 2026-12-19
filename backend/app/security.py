import hashlib
import hmac
import re
import secrets
from datetime import timedelta

from werkzeug.security import check_password_hash, generate_password_hash

from .db import iso, now_iso, utcnow

GMAIL_RE = re.compile(r"^[a-z0-9._%+\-]{3,64}@gmail\.com$")


def normalize_email(email):
    return (email or "").strip().lower()


def is_gmail(email):
    return bool(GMAIL_RE.match(email))


def canonical_email(email):
    """Les points et les alias +xxx de Gmail désignent la même boîte : évite les inscriptions multiples."""
    local, _, domain = email.partition("@")
    local = local.split("+")[0].replace(".", "")
    return f"{local}@gmail.com"


def password_error(pw):
    if len(pw or "") < 8 or len(pw) > 128:
        return "password_length"
    if not re.search(r"[A-Za-z]", pw) or not re.search(r"\d", pw):
        return "password_weak"
    return None


def hash_password(pw):
    return generate_password_hash(pw)


def verify_password(h, pw):
    return check_password_hash(h, pw)


def make_code():
    return "".join(str(secrets.randbelow(10)) for _ in range(6))


def hash_code(secret, email, code):
    return hmac.new(secret.encode(), f"{email}:{code}".encode(), hashlib.sha256).hexdigest()


def make_token():
    raw = secrets.token_urlsafe(18).replace("-", "A").replace("_", "B")
    return "XC-" + raw[:24].upper()


def hash_token(raw):
    return hashlib.sha256(raw.strip().encode()).hexdigest()


def const_eq(a, b):
    return hmac.compare_digest(a.encode(), b.encode())


def rate_ok(db, key, limit, window_seconds):
    """Limiteur persistant (valable avec plusieurs processus). Enregistre la tentative."""
    since = iso(utcnow() - timedelta(seconds=window_seconds))
    db.execute("DELETE FROM rate_events WHERE at < ?", (since,))
    n = db.one("SELECT COUNT(*) AS n FROM rate_events WHERE k=? AND at>=?", (key, since))["n"]
    if n >= limit:
        db.commit()
        return False
    db.execute("INSERT INTO rate_events(k, at) VALUES(?,?)", (key, now_iso()))
    db.commit()
    return True
