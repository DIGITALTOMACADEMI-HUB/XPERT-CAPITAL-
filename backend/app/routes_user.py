from datetime import timedelta

from flask import Blueprint, current_app, g, jsonify, request, session

from . import mailer, security
from .access import notify, user_access, user_status
from .db import iso, now_iso, utcnow, parse_iso
from .routes_public import current_user, err, user_json

bp = Blueprint("user", __name__)
CODE_TTL_MIN = 15
MAX_CODE_ATTEMPTS = 5


def ip():
    return request.remote_addr or "?"


def _issue_code(u, purpose):
    cfg = current_app.config["XC"]
    code = security.make_code()
    g.db.execute("UPDATE users SET code_hash=?, code_expires=?, code_attempts=0, code_sent_at=?, code_purpose=? WHERE id=?",
                 (security.hash_code(cfg["SECRET_KEY"], u["email"], code), iso(utcnow() + timedelta(minutes=CODE_TTL_MIN)),
                  now_iso(), purpose, u["id"]))
    g.db.commit()
    if purpose == "verify":
        subject = "XPERT CAPITAL - Code de vérification / Verification code"
        body = (f"Votre code de vérification : {code}\nIl expire dans {CODE_TTL_MIN} minutes.\n\n"
                f"Your verification code: {code}\nIt expires in {CODE_TTL_MIN} minutes.")
    else:
        subject = "XPERT CAPITAL - Réinitialisation / Password reset"
        body = (f"Code de réinitialisation du mot de passe : {code}\nIl expire dans {CODE_TTL_MIN} minutes.\n\n"
                f"Password reset code: {code}\nIt expires in {CODE_TTL_MIN} minutes.")
    mailer.send_email(cfg, u["email"], subject, body)


def _body():
    return request.get_json(silent=True) or {}


@bp.post("/auth/register")
def register():
    if not security.rate_ok(g.db, f"reg:{ip()}", 5, 3600):
        return err("rate_limited", 429)
    d = _body()
    email = security.normalize_email(d.get("email"))
    pw, pw2 = d.get("password") or "", d.get("confirm") or ""
    if not security.is_gmail(email):
        return err("gmail_only")
    e = security.password_error(pw)
    if e:
        return err(e)
    if pw != pw2:
        return err("password_mismatch")
    canon = security.canonical_email(email)
    existing = g.db.one("SELECT * FROM users WHERE canon=?", (canon,))
    if existing and existing["is_verified"]:
        return err("email_exists", 409)
    if existing:  # compte jamais vérifié : on le remplace
        g.db.execute("DELETE FROM users WHERE id=?", (existing["id"],))
    uid = g.db.insert("INSERT INTO users(email,canon,password_hash,created_at) VALUES(?,?,?,?)",
                      (email, canon, security.hash_password(pw), now_iso()))
    g.db.commit()
    u = g.db.one("SELECT * FROM users WHERE id=?", (uid,))
    try:
        _issue_code(u, "verify")
    except mailer.MailError as exc:
        g.db.execute("DELETE FROM users WHERE id=?", (uid,))
        g.db.commit()
        return err(str(exc), 503)
    return {"ok": True}


def _check_code(u, code, purpose):
    if not u or u["code_purpose"] != purpose or not u["code_hash"] or not u["code_expires"]:
        return "code_invalid"
    if u["code_expires"] < now_iso():
        return "code_expired"
    if u["code_attempts"] >= MAX_CODE_ATTEMPTS:
        return "code_locked"
    cfg = current_app.config["XC"]
    ok = security.const_eq(u["code_hash"], security.hash_code(cfg["SECRET_KEY"], u["email"], (code or "").strip()))
    if not ok:
        g.db.execute("UPDATE users SET code_attempts=code_attempts+1 WHERE id=?", (u["id"],))
        g.db.commit()
        return "code_invalid"
    return None


@bp.post("/auth/verify")
def verify():
    d = _body()
    email = security.normalize_email(d.get("email"))
    if not security.rate_ok(g.db, f"verify:{ip()}", 20, 900):
        return err("rate_limited", 429)
    u = g.db.one("SELECT * FROM users WHERE email=?", (email,))
    e = _check_code(u, d.get("code"), "verify")
    if e:
        return err(e)
    g.db.execute("UPDATE users SET is_verified=1, code_hash=NULL, code_expires=NULL, code_purpose=NULL WHERE id=?", (u["id"],))
    g.db.commit()
    return {"ok": True}


@bp.post("/auth/resend")
def resend():
    email = security.normalize_email(_body().get("email"))
    if not security.rate_ok(g.db, f"resend:{email}", 3, 3600):
        return err("rate_limited", 429)
    u = g.db.one("SELECT * FROM users WHERE email=? AND is_verified=0", (email,))
    if u:
        if u["code_sent_at"] and parse_iso(u["code_sent_at"]) > utcnow() - timedelta(seconds=60):
            return err("resend_wait", 429)
        try:
            _issue_code(u, "verify")
        except mailer.MailError as exc:
            return err(str(exc), 503)
    return {"ok": True}


@bp.post("/auth/login")
def login():
    d = _body()
    email = security.normalize_email(d.get("email"))
    if not security.rate_ok(g.db, f"login:{ip()}:{email}", 5, 900):
        return err("rate_limited", 429)
    u = g.db.one("SELECT * FROM users WHERE email=?", (email,))
    if not u or not security.verify_password(u["password_hash"], d.get("password") or ""):
        return err("bad_credentials", 401)
    if not u["is_verified"]:
        return err("not_verified", 403)
    if u["is_blocked"]:
        return err("account_blocked", 403)
    session.clear()
    session["csrf"] = security.make_token()
    session["uid"] = u["id"]
    session.permanent = True
    g.db.execute("UPDATE users SET last_login=? WHERE id=?", (now_iso(), u["id"]))
    g.db.commit()
    return {"ok": True, "csrf": session["csrf"], "user": user_json(g.db, u)}


@bp.post("/auth/logout")
def logout():
    session.pop("uid", None)
    return {"ok": True}


@bp.post("/auth/forgot")
def forgot():
    email = security.normalize_email(_body().get("email"))
    if not security.rate_ok(g.db, f"forgot:{ip()}", 5, 3600) or not security.rate_ok(g.db, f"forgot:{email}", 3, 3600):
        return err("rate_limited", 429)
    u = g.db.one("SELECT * FROM users WHERE email=? AND is_verified=1", (email,))
    if u:
        try:
            _issue_code(u, "reset")
        except mailer.MailError as exc:
            return err(str(exc), 503)
    return {"ok": True}  # même réponse si le compte n'existe pas


@bp.post("/auth/reset")
def reset():
    d = _body()
    email = security.normalize_email(d.get("email"))
    if not security.rate_ok(g.db, f"reset:{ip()}", 10, 900):
        return err("rate_limited", 429)
    u = g.db.one("SELECT * FROM users WHERE email=?", (email,))
    e = _check_code(u, d.get("code"), "reset")
    if e:
        return err(e)
    pw = d.get("password") or ""
    e = security.password_error(pw)
    if e:
        return err(e)
    if pw != d.get("confirm"):
        return err("password_mismatch")
    g.db.execute("UPDATE users SET password_hash=?, code_hash=NULL, code_expires=NULL, code_purpose=NULL WHERE id=?",
                 (security.hash_password(pw), u["id"]))
    g.db.commit()
    return {"ok": True}


def need_user():
    u = current_user()
    return u


@bp.get("/me")
def me():
    u = need_user()
    if not u:
        return err("login_required", 401)
    return user_json(g.db, u)


@bp.get("/me/access-log")
def access_log():
    u = need_user()
    if not u:
        return err("login_required", 401)
    return {"items": g.db.all("SELECT l.at, m.home, m.away, m.league FROM access_log l JOIN matches m ON m.id=l.match_id WHERE l.user_id=? ORDER BY l.id DESC LIMIT 100", (u["id"],))}


@bp.post("/token/activate")
def activate():
    u = need_user()
    if not u:
        return err("login_required", 401)
    if user_status(u) in ("blocked", "suspended"):
        return err("account_" + user_status(u), 403)
    if not security.rate_ok(g.db, f"tok:{u['id']}", 10, 3600):
        return err("rate_limited", 429)
    raw = (_body().get("token") or "").strip()
    t = g.db.one("SELECT * FROM tokens WHERE token_hash=?", (security.hash_token(raw),)) if raw else None
    if not t:
        return err("token_invalid")
    if not t["is_active"]:
        return err("token_disabled")
    if t["expires_at"] and t["expires_at"] <= now_iso():
        return err("token_expired")
    if not t["is_general"] and t["email"] != u["email"]:
        return err("token_wrong_account")
    if not g.db.one("SELECT id FROM grants WHERE user_id=? AND token_id=?", (u["id"], t["id"])):
        g.db.insert("INSERT INTO grants(user_id,token_id,activated_at) VALUES(?,?,?)", (u["id"], t["id"], now_iso()))
    notify(g.db, "Accès activé / Access activated",
           f"Votre accès est actif jusqu'au {(t['expires_at'] or 'illimité')[:10]}.\nYour access is active until {(t['expires_at'] or 'unlimited')[:10]}.",
           "success", user_id=u["id"], sent_by="system")
    g.db.commit()
    return {"ok": True, "access": user_access(g.db, u)}


@bp.get("/notifications")
def notifications():
    u = need_user()
    if not u:
        return err("login_required", 401)
    rows = g.db.all(
        """SELECT n.id, n.title, n.message, n.type, n.created_at,
                  (r.user_id IS NOT NULL) AS is_read
           FROM notifications n LEFT JOIN notification_reads r ON r.notification_id=n.id AND r.user_id=?
           WHERE (n.user_id=? OR (n.user_id IS NULL AND n.created_at>=?)) ORDER BY n.id DESC LIMIT 100""",
        (u["id"], u["id"], u["created_at"]))
    for r in rows:
        r["is_read"] = bool(r["is_read"])
    return {"items": rows, "unread": sum(1 for r in rows if not r["is_read"])}


@bp.post("/notifications/read")
def notifications_read():
    u = need_user()
    if not u:
        return err("login_required", 401)
    ids = [r["id"] for r in g.db.all("SELECT id FROM notifications WHERE user_id=? OR user_id IS NULL", (u["id"],))]
    for i in ids:
        g.db.execute("INSERT INTO notification_reads(user_id,notification_id) VALUES(?,?) ON CONFLICT DO NOTHING", (u["id"], i))
    g.db.commit()
    return {"ok": True}
