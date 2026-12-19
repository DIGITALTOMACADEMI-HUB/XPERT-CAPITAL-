import json
import re
from datetime import timedelta
from functools import wraps

from flask import Blueprint, current_app, g, request, session

from . import pipeline, security
from .access import admin_log, notify, user_access, user_status
from .config import DEFAULT_SETTINGS
from .db import get_setting, iso, now_iso, parse_iso, set_setting, utcnow
from .providers.http import provider_status, usage
from .routes_public import err
from .routes_user import ip

bp = Blueprint("admin", __name__)
ADMIN_TTL_H = 2


def admin_required(fn):
    @wraps(fn)
    def w(*a, **k):
        if session.get("admin_until", "") <= now_iso():
            return err("admin_required", 401)
        return fn(*a, **k)
    return w


def _b():
    return request.get_json(silent=True) or {}


def _check_admin_code(code):
    cfg = current_app.config["XC"]
    h = get_setting(g.db, "admin_password_hash")
    if h:
        return security.verify_password(h, code)
    initial = cfg["ADMIN_INITIAL_CODE"]
    return bool(initial) and security.const_eq(initial, code)


@bp.post("/login")
def login():
    if not security.rate_ok(g.db, f"admin:{ip()}", 5, 900):
        return err("rate_limited", 429)
    code = _b().get("code") or ""
    if not _check_admin_code(code):
        admin_log(g.db, "login_failed", "", ip())
        g.db.commit()
        return err("bad_admin_code", 401)
    session["admin_until"] = iso(utcnow() + timedelta(hours=ADMIN_TTL_H))
    admin_log(g.db, "login", "", ip())
    g.db.commit()
    return {"ok": True, "must_change_password": not get_setting(g.db, "admin_password_hash")}


@bp.post("/logout")
def logout():
    session.pop("admin_until", None)
    return {"ok": True}


@bp.post("/password")
@admin_required
def change_password():
    d = _b()
    if not _check_admin_code(d.get("current") or ""):
        return err("bad_admin_code", 401)
    new = d.get("new") or ""
    if len(new) < 10 or not re.search(r"[A-Za-z]", new) or not re.search(r"\d", new):
        return err("admin_password_weak")
    set_setting(g.db, "admin_password_hash", security.hash_password(new))
    admin_log(g.db, "password_changed", "", ip())
    g.db.commit()
    return {"ok": True}


@bp.get("/stats")
@admin_required
def stats():
    cfg = current_app.config["XC"]
    q = lambda sql, p=(): g.db.one(sql, p)["n"]
    now = now_iso()
    active_exp = "(t.expires_at IS NULL OR t.expires_at>?)"
    providers = {}
    for p, lim in (("apifootball", cfg["API_FOOTBALL_DAILY_LIMIT"]), ("sportscore", cfg["SPORTSCORE_DAILY_LIMIT"]), ("basketlog", 200)):
        s = provider_status(g.db, p)
        s["used_today"] = usage(g.db, p)
        s["limit"] = lim
        s["configured"] = bool(cfg["API_FOOTBALL_KEY"]) if p == "apifootball" else True
        providers[p] = s
    return {
        "users_total": q("SELECT COUNT(*) AS n FROM users"),
        "users_active": q("SELECT COUNT(*) AS n FROM users WHERE is_verified=1 AND is_blocked=0 AND is_suspended=0"),
        "users_blocked": q("SELECT COUNT(*) AS n FROM users WHERE is_blocked=1"),
        "tokens_active": q(f"SELECT COUNT(*) AS n FROM tokens t WHERE t.is_active=1 AND {active_exp}", (now,)),
        "tokens_expired": q("SELECT COUNT(*) AS n FROM tokens WHERE expires_at IS NOT NULL AND expires_at<=?", (now,)),
        "tokens_available": q(f"SELECT COUNT(*) AS n FROM tokens t WHERE t.is_active=1 AND {active_exp} AND NOT EXISTS (SELECT 1 FROM grants g WHERE g.token_id=t.id)", (now,)),
        "matches_total": q("SELECT COUNT(*) AS n FROM matches"),
        "matches_analyzed": q("SELECT COUNT(*) AS n FROM analyses"),
        "predictions_published": q("SELECT COUNT(*) AS n FROM analyses"),
        "predictions_evaluated": q("SELECT COUNT(*) AS n FROM analyses WHERE correct IS NOT NULL"),
        "predictions_correct": q("SELECT COUNT(*) AS n FROM analyses WHERE correct=1"),
        "providers": providers,
        "log": g.db.all("SELECT action, detail, ip, at FROM admin_log ORDER BY id DESC LIMIT 50"),
    }


# ---- Tokens ----
def _token_json(t):
    users = g.db.all("SELECT u.email, gr.activated_at FROM grants gr JOIN users u ON u.id=gr.user_id WHERE gr.token_id=?", (t["id"],))
    return {"id": t["id"], "name": t["name"], "hint": t["token_hint"], "email": t["email"], "general": bool(t["is_general"]),
            "expires_at": t["expires_at"], "active": bool(t["is_active"]), "created_at": t["created_at"],
            "expired": bool(t["expires_at"] and t["expires_at"] <= now_iso()), "users": users}


def _parse_exp(d):
    if d.get("duration_days") not in (None, ""):
        try:
            n = int(d["duration_days"])
        except (TypeError, ValueError):
            return False
        if not 1 <= n <= 3650:
            return False
        return iso(utcnow() + timedelta(days=n))
    v = d.get("expires_at")
    if v in (None, ""):
        return None
    try:
        return iso(parse_iso(v if v.endswith("Z") else v[:19] + "Z") if "T" in v else parse_iso(v + "T23:59:59Z"))
    except Exception:
        return False


@bp.get("/tokens")
@admin_required
def tokens_list():
    return {"items": [_token_json(t) for t in g.db.all("SELECT * FROM tokens ORDER BY id DESC")]}


@bp.post("/tokens")
@admin_required
def tokens_create():
    d = _b()
    name = (d.get("name") or "").strip()[:80]
    if not name:
        return err("name_required")
    general = bool(d.get("general"))
    email = security.normalize_email(d.get("email"))
    if not general and not security.is_gmail(email):
        return err("gmail_only")
    exp = _parse_exp(d)
    if exp is False:
        return err("bad_date")
    raw = security.make_token()
    tid = g.db.insert("INSERT INTO tokens(name,token_hash,token_hint,email,is_general,expires_at,created_at) VALUES(?,?,?,?,?,?,?)",
                      (name, security.hash_token(raw), raw[-4:], None if general else email, 1 if general else 0, exp, now_iso()))
    admin_log(g.db, "token_create", f"{name} general={general} email={email or '-'} exp={exp}", ip())
    g.db.commit()
    return {"token": raw, "item": _token_json(g.db.one("SELECT * FROM tokens WHERE id=?", (tid,)))}  # affiché une seule fois


@bp.patch("/tokens/<int:tid>")
@admin_required
def tokens_update(tid):
    t = g.db.one("SELECT * FROM tokens WHERE id=?", (tid,))
    if not t:
        return err("not_found", 404)
    d = _b()
    if "name" in d and d["name"].strip():
        g.db.execute("UPDATE tokens SET name=? WHERE id=?", (d["name"].strip()[:80], tid))
    if "active" in d:
        g.db.execute("UPDATE tokens SET is_active=? WHERE id=?", (1 if d["active"] else 0, tid))
        admin_log(g.db, "token_enable" if d["active"] else "token_disable", t["name"], ip())
        for gr in g.db.all("SELECT user_id FROM grants WHERE token_id=?", (tid,)):
            notify(g.db, "Accès réactivé / Access re-enabled" if d["active"] else "Accès désactivé / Access disabled",
                   "Votre token a été " + ("réactivé." if d["active"] else "désactivé.") + "\nYour token was " + ("re-enabled." if d["active"] else "disabled."),
                   "warning", user_id=gr["user_id"], sent_by="admin")
    if "extend_days" in d:
        try:
            n = int(d["extend_days"])
        except (TypeError, ValueError):
            return err("bad_date")
        base = parse_iso(t["expires_at"]) if t["expires_at"] else utcnow()
        if base < utcnow() and n > 0:
            base = utcnow()
        g.db.execute("UPDATE tokens SET expires_at=? WHERE id=?", (iso(base + timedelta(days=n)), tid))
        admin_log(g.db, "token_extend", f"{t['name']} {n:+d}j", ip())
    elif "expires_at" in d or "duration_days" in d:
        exp = _parse_exp(d)
        if exp is False:
            return err("bad_date")
        g.db.execute("UPDATE tokens SET expires_at=? WHERE id=?", (exp, tid))
        admin_log(g.db, "token_expiry", f"{t['name']} -> {exp}", ip())
    g.db.commit()
    return _token_json(g.db.one("SELECT * FROM tokens WHERE id=?", (tid,)))


@bp.delete("/tokens/<int:tid>")
@admin_required
def tokens_delete(tid):
    t = g.db.one("SELECT name FROM tokens WHERE id=?", (tid,))
    if not t:
        return err("not_found", 404)
    g.db.execute("DELETE FROM tokens WHERE id=?", (tid,))
    admin_log(g.db, "token_delete", t["name"], ip())
    g.db.commit()
    return {"ok": True}


# ---- Users ----
def _user_json(u):
    t = None
    acc = user_access(g.db, u)
    g_row = g.db.one("SELECT gr.id, gr.expires_override, t.name, t.expires_at FROM grants gr JOIN tokens t ON t.id=gr.token_id WHERE gr.user_id=? ORDER BY gr.id DESC", (u["id"],))
    return {"id": u["id"], "email": u["email"], "status": user_status(u), "created_at": u["created_at"], "last_login": u["last_login"],
            "access": acc, "token": g_row["name"] if g_row else None}


@bp.get("/users")
@admin_required
def users_list():
    q = f"%{(request.args.get('q') or '').strip().lower()}%"
    rows = g.db.all("SELECT * FROM users WHERE email LIKE ? ORDER BY id DESC LIMIT 200", (q,))
    return {"items": [_user_json(u) for u in rows]}


@bp.patch("/users/<int:uid>")
@admin_required
def users_update(uid):
    u = g.db.one("SELECT * FROM users WHERE id=?", (uid,))
    if not u:
        return err("not_found", 404)
    d = _b()
    msgs = {("is_blocked", 1): ("Compte bloqué / Account blocked", "Votre compte a été bloqué.\nYour account was blocked."),
            ("is_blocked", 0): ("Compte débloqué / Account unblocked", "Votre compte a été débloqué.\nYour account was unblocked."),
            ("is_suspended", 1): ("Accès suspendu / Access suspended", "Votre accès a été suspendu.\nYour access was suspended."),
            ("is_suspended", 0): ("Accès réactivé / Access reactivated", "Votre accès a été réactivé.\nYour access was reactivated.")}
    for field in ("is_blocked", "is_suspended"):
        if field in d:
            v = 1 if d[field] else 0
            g.db.execute(f"UPDATE users SET {field}=? WHERE id=?", (v, uid))
            admin_log(g.db, f"user_{field}_{v}", u["email"], ip())
            title, msg = msgs[(field, v)]
            notify(g.db, title, msg, "warning", user_id=uid, sent_by="admin")
    if "access_until" in d:
        exp = _parse_exp({"expires_at": d["access_until"]})
        if exp is False:
            return err("bad_date")
        n = g.db.execute("UPDATE grants SET expires_override=? WHERE user_id=?", (exp, uid)).rowcount
        if not n:
            return err("no_access_to_modify")
        admin_log(g.db, "user_access_until", f"{u['email']} -> {exp}", ip())
    g.db.commit()
    return _user_json(g.db.one("SELECT * FROM users WHERE id=?", (uid,)))


@bp.delete("/users/<int:uid>")
@admin_required
def users_delete(uid):
    u = g.db.one("SELECT email FROM users WHERE id=?", (uid,))
    if not u:
        return err("not_found", 404)
    g.db.execute("DELETE FROM users WHERE id=?", (uid,))
    admin_log(g.db, "user_delete", u["email"], ip())
    g.db.commit()
    return {"ok": True}


# ---- Notifications ----
@bp.get("/notifications")
@admin_required
def notif_list():
    return {"items": g.db.all("SELECT n.id, n.title, n.message, n.type, n.created_at, n.sent_by, u.email AS target FROM notifications n LEFT JOIN users u ON u.id=n.user_id ORDER BY n.id DESC LIMIT 100")}


@bp.post("/notifications")
@admin_required
def notif_send():
    d = _b()
    title, msg = (d.get("title") or "").strip()[:120], (d.get("message") or "").strip()[:1000]
    ntype = d.get("type") if d.get("type") in ("info", "analysis", "maintenance", "update", "expiry", "warning") else "info"
    if not title or not msg:
        return err("title_message_required")
    uid = None
    target = security.normalize_email(d.get("email"))
    if target:
        u = g.db.one("SELECT id FROM users WHERE email=?", (target,))
        if not u:
            return err("user_not_found", 404)
        uid = u["id"]
    notify(g.db, title, msg, ntype, user_id=uid, sent_by="admin")
    admin_log(g.db, "notification", f"{title} -> {target or 'all'}", ip())
    g.db.commit()
    return {"ok": True}


# ---- Settings / jobs ----
@bp.get("/settings")
@admin_required
def settings_get():
    return {k: get_setting(g.db, k, v) for k, v in DEFAULT_SETTINGS.items()}


@bp.put("/settings")
@admin_required
def settings_put():
    d = _b()
    for k in DEFAULT_SETTINGS:
        if k not in d:
            continue
        v = str(d[k]).strip()
        ok = {"telegram1": r"^https://t\.me/[A-Za-z0-9_]{3,64}$", "telegram2": r"^https://t\.me/[A-Za-z0-9_]{3,64}$",
              "whatsapp": r"^\+\d{6,15}$", "telegram_contact": r"^@[A-Za-z0-9_]{3,64}$"}[k]
        if not re.match(ok, v.replace(" ", "") if k == "whatsapp" else v):
            return err("bad_" + k)
        set_setting(g.db, k, v.replace(" ", "") if k == "whatsapp" else v)
    admin_log(g.db, "settings_update", ",".join(d.keys()), ip())
    g.db.commit()
    return {k: get_setting(g.db, k, v) for k, v in DEFAULT_SETTINGS.items()}


@bp.post("/jobs/run")
@admin_required
def run_job():
    cfg = current_app.config["XC"]
    what = _b().get("job")
    if what == "refresh":
        res = pipeline.refresh_matches(cfg, g.db)
    elif what == "selection":
        res = {"selected": pipeline.run_selection(cfg, g.db)}
    elif what == "results":
        res = {"updated": pipeline.update_results(cfg, g.db)}
    else:
        return err("unknown_job")
    admin_log(g.db, "job_" + what, json.dumps(res)[:200], ip())
    g.db.commit()
    return res
