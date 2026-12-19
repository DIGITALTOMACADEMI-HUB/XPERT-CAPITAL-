import json
from flask import Blueprint, current_app, g, jsonify, request, session

from .access import can_view, notify, user_access, user_status
from .db import get_setting, now_iso
from .config import DEFAULT_SETTINGS
from .pipeline import today
from .providers.common import norm
from .providers.http import provider_status

bp = Blueprint("public", __name__)


def err(code, status=400):
    return jsonify({"error": code}), status


def current_user():
    uid = session.get("uid")
    if not uid:
        return None
    u = g.db.one("SELECT * FROM users WHERE id=?", (uid,))
    if not u or u["is_blocked"] or not u["is_verified"]:
        session.pop("uid", None)
        return None
    return u


def public_settings(db):
    return {k: get_setting(db, k, v) for k, v in DEFAULT_SETTINGS.items()}


def user_json(db, u):
    acc = user_access(db, u)
    return {"email": u["email"], "status": user_status(u), "access": acc, "created_at": u["created_at"], "last_login": u["last_login"]}


@bp.get("/health")
def health():
    g.db.one("SELECT 1 AS ok")
    return {"status": "ok"}


@bp.get("/bootstrap")
def bootstrap():
    u = current_user()
    return {"csrf": session["csrf"], "user": user_json(g.db, u) if u else None, "settings": public_settings(g.db),
            "admin": bool(session.get("admin_until", "") > now_iso())}


@bp.get("/settings")
def settings():
    return public_settings(g.db)


@bp.get("/matches")
def matches():
    cfg = current_app.config["XC"]
    sport = request.args.get("sport")
    status = request.args.get("status")
    league = request.args.get("league")
    country = request.args.get("country")
    q = norm(request.args.get("q", ""))
    date = request.args.get("date") or today(cfg)
    sql, params = "SELECT m.*, (a.match_id IS NOT NULL) AS analyzed FROM matches m LEFT JOIN analyses a ON a.match_id=m.id WHERE 1=1", []
    if date != "all":
        sql += " AND m.day=?"
        params.append(date)
    if sport in ("football", "basketball"):
        sql += " AND m.sport=?"
        params.append(sport)
    if status in ("live", "upcoming", "finished"):
        sql += " AND m.status=?"
        params.append(status)
    if league:
        sql += " AND m.league=?"
        params.append(league)
    if country:
        sql += " AND m.country=?"
        params.append(country)
    sql += " ORDER BY m.kickoff LIMIT 600"
    rows = g.db.all(sql, params)
    if q:
        rows = [r for r in rows if q in norm(f"{r['home']} {r['away']} {r['league']}")]
    out = [{"id": r["id"], "sport": r["sport"], "league": r["league"], "country": r["country"], "home": r["home"],
            "away": r["away"], "kickoff": r["kickoff"], "status": r["status"], "home_score": r["home_score"],
            "away_score": r["away_score"], "analyzed": bool(r["analyzed"]), "locked": not bool(r["analyzed"])} for r in rows]
    base = g.db.all("SELECT DISTINCT league, country FROM matches" + ("" if date == "all" else " WHERE day=?"), [] if date == "all" else [date])
    return {"matches": out, "date": date,
            "leagues": sorted({b["league"] for b in base if b["league"]}),
            "countries": sorted({b["country"] for b in base if b["country"]}),
            "daily_status": get_setting(g.db, f"daily_status:{today(cfg)}", "pending")}


@bp.get("/matches/<mid>/analysis")
def analysis(mid):
    u = current_user()
    if not u:
        return err("login_required", 401)
    if not can_view(g.db, u):
        return err("access_required", 403)
    row = g.db.one("SELECT a.payload, m.home_score, m.away_score, m.status FROM analyses a JOIN matches m ON m.id=a.match_id WHERE a.match_id=?", (mid,))
    if not row:
        return err("analysis_locked", 403)
    g.db.execute("INSERT INTO access_log(user_id,match_id,at) VALUES(?,?,?)", (u["id"], mid, now_iso()))
    g.db.commit()
    data = json.loads(row["payload"])
    data["result"] = {"status": row["status"], "home": row["home_score"], "away": row["away_score"]}
    return data


@bp.get("/analyses")
def analyses_list():
    """Liste des analyses du jour : métadonnées seulement (le contenu reste protégé)."""
    cfg = current_app.config["XC"]
    rows = g.db.all("SELECT m.id, m.sport, m.league, m.home, m.away, m.kickoff FROM analyses a JOIN matches m ON m.id=a.match_id WHERE a.day=? ORDER BY m.kickoff", (today(cfg),))
    return {"analyses": rows, "daily_status": get_setting(g.db, f"daily_status:{today(cfg)}", "pending")}


@bp.get("/performance")
def performance():
    r = g.db.one("SELECT COUNT(*) AS n, COALESCE(SUM(correct),0) AS ok FROM analyses WHERE correct IS NOT NULL")
    return {"evaluated": r["n"], "correct": r["ok"]}
