"""API-Football (api-sports.io) : calendrier, prédictions, blessures. Clé requise (gratuit : 100 req/jour)."""
from .common import day_of, items_of, name_of, to_float, to_iso, to_int
from .http import get_json

BASE = "https://v3.football.api-sports.io"
LIVE = {"1H", "HT", "2H", "ET", "BT", "P", "LIVE", "INT"}
DONE = {"FT", "AET", "PEN"}
OFF = {"PST", "CANC", "ABD", "SUSP", "AWD", "WO"}


def _status(short):
    if short in LIVE:
        return "live"
    if short in DONE:
        return "finished"
    if short in OFF:
        return "postponed"
    return "upcoming"


def _hdr(cfg):
    return {"x-apisports-key": cfg["API_FOOTBALL_KEY"]}


def fixtures(cfg, db, date):
    if not cfg["API_FOOTBALL_KEY"]:
        return []
    data = get_json(db, "apifootball", f"{BASE}/fixtures", {"date": date, "timezone": "UTC"}, _hdr(cfg),
                    ttl=900, daily_limit=cfg["API_FOOTBALL_DAILY_LIMIT"])
    out = []
    for f in items_of(data, ("response",)):
        try:
            ko = to_iso(f["fixture"]["date"])
            if not ko:
                continue
            out.append({
                "source": "af", "ext_id": str(f["fixture"]["id"]), "sport": "football",
                "league": name_of(f["league"].get("name")), "country": name_of(f["league"].get("country")),
                "league_id": to_int(f["league"].get("id")), "season": to_int(f["league"].get("season")),
                "home": name_of(f["teams"]["home"]), "away": name_of(f["teams"]["away"]),
                "kickoff": ko, "status": _status(f["fixture"]["status"].get("short")),
                "home_score": to_int(f["goals"].get("home")), "away_score": to_int(f["goals"].get("away")),
            })
        except (KeyError, TypeError, AttributeError):
            continue
    return out


def prediction(cfg, db, fixture_id):
    data = get_json(db, "apifootball", f"{BASE}/predictions", {"fixture": fixture_id}, _hdr(cfg),
                    ttl=6 * 3600, daily_limit=cfg["API_FOOTBALL_DAILY_LIMIT"])
    resp = items_of(data, ("response",))
    return resp[0] if resp else None


def injuries(cfg, db, fixture_id):
    data = get_json(db, "apifootball", f"{BASE}/injuries", {"fixture": fixture_id}, _hdr(cfg),
                    ttl=3 * 3600, daily_limit=cfg["API_FOOTBALL_DAILY_LIMIT"])
    out = []
    for i in items_of(data, ("response",)):
        try:
            out.append({"player": i["player"]["name"], "team": i["team"]["name"],
                        "type": i["player"].get("type"), "reason": i["player"].get("reason"),
                        "source": "API-Football"})
        except (KeyError, TypeError):
            continue
    return out


def parse_prediction(resp):
    """Extrait les moyennes réelles utilisées par le modèle. Toute valeur absente reste None."""
    def g(path):
        cur = resp
        for p in path:
            if not isinstance(cur, dict):
                return None
            cur = cur.get(p)
        return cur
    t = "teams"
    out = {
        "home_for": to_float(g([t, "home", "league", "goals", "for", "average", "home"])),
        "home_against": to_float(g([t, "home", "league", "goals", "against", "average", "home"])),
        "away_for": to_float(g([t, "away", "league", "goals", "for", "average", "away"])),
        "away_against": to_float(g([t, "away", "league", "goals", "against", "average", "away"])),
        "form_home": (g([t, "home", "league", "form"]) or "")[-10:] or None,
        "form_away": (g([t, "away", "league", "form"]) or "")[-10:] or None,
        "api_percent": {k: to_float(g(["predictions", "percent", k])) for k in ("home", "draw", "away")},
        "api_advice": g(["predictions", "advice"]),
        "home_id": g([t, "home", "id"]), "away_id": g([t, "away", "id"]),
    }
    h2h = []
    for f in resp.get("h2h") or []:
        try:
            h2h.append({"home_id": f["teams"]["home"]["id"], "home": f["teams"]["home"]["name"],
                        "away": f["teams"]["away"]["name"], "hg": f["goals"]["home"], "ag": f["goals"]["away"],
                        "date": (f["fixture"]["date"] or "")[:10]})
        except (KeyError, TypeError):
            continue
    out["h2h"] = [x for x in h2h if x["hg"] is not None and x["ag"] is not None][:10]
    return out
