from .db import now_iso


def user_access(db, user):
    """Accès actif le plus long de l'utilisateur, ou None. Calculé à chaque requête côté serveur."""
    rows = db.all(
        """SELECT t.id AS token_id, t.name, t.is_general, COALESCE(g.expires_override, t.expires_at) AS exp
           FROM grants g JOIN tokens t ON t.id=g.token_id
           WHERE g.user_id=? AND t.is_active=1 AND (t.is_general=1 OR t.email=?)""",
        (user["id"], user["email"]))
    now = now_iso()
    best = None
    for r in rows:
        if r["exp"] is not None and r["exp"] <= now:
            continue
        key = r["exp"] or "9999"
        if best is None or key > (best["exp"] or "9999"):
            best = r
    if best is None:
        return None
    return {"token_name": best["name"], "expires_at": best["exp"], "general": bool(best["is_general"])}


def user_status(user):
    if user["is_blocked"]:
        return "blocked"
    if user["is_suspended"]:
        return "suspended"
    if not user["is_verified"]:
        return "pending"
    return "active"


def can_view(db, user):
    return user_status(user) == "active" and user_access(db, user) is not None


def notify(db, title, message, ntype="info", user_id=None, dedupe=None, sent_by=None):
    if dedupe and db.one("SELECT id FROM notifications WHERE dedupe=?", (dedupe,)):
        return None
    nid = db.insert(
        "INSERT INTO notifications(user_id,title,message,type,dedupe,created_at,sent_by) VALUES(?,?,?,?,?,?,?)",
        (user_id, title, message, ntype, dedupe, now_iso(), sent_by))
    return nid


def admin_log(db, action, detail="", ip=""):
    db.execute("INSERT INTO admin_log(action,detail,ip,at) VALUES(?,?,?,?)", (action, detail[:500], ip, now_iso()))
