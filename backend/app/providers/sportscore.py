"""SportScore (widget API, sans clé). Sert de calendrier gratuit. Attribution obligatoire dans le pied de page."""
from .common import items_of, name_of, to_iso, to_int
from .http import get_json

BASE = "https://sportscore.com/api/widget/matches/"
LIVE = ("live", "inprogress", "in_progress", "halftime", "1st", "2nd")
DONE = ("finished", "ended", "ft", "after")


def _status(s):
    s = str(s or "").lower().replace(" ", "_")
    if any(k in s for k in LIVE):
        return "live"
    if any(s.startswith(k) or s == k for k in DONE):
        return "finished"
    if any(k in s for k in ("postponed", "cancel", "abandon", "suspend")):
        return "postponed"
    return "upcoming"


def _score(v):
    if isinstance(v, dict):
        v = v.get("current", v.get("total", v.get("score")))
    return to_int(v)


def matches(cfg, db, sport, date):
    if not cfg["SPORTSCORE_ENABLED"]:
        return []
    data = get_json(db, "sportscore", BASE, {"sport": sport, "date": date}, ttl=600,
                    daily_limit=cfg["SPORTSCORE_DAILY_LIMIT"])
    out = []
    for m in items_of(data):
        if not isinstance(m, dict):
            continue
        home = name_of(m.get("home_team") or m.get("home") or m.get("homeTeam"))
        away = name_of(m.get("away_team") or m.get("away") or m.get("awayTeam"))
        ko = None
        for k in ("start_at", "start_time", "startTime", "kickoff", "date", "timestamp", "start_timestamp"):
            ko = to_iso(m.get(k))
            if ko:
                break
        if not (home and away and ko):
            continue
        out.append({
            "source": "ss", "ext_id": str(m.get("id") or m.get("slug") or f"{home}-{away}-{ko}"), "sport": sport,
            "league": name_of(m.get("league") or m.get("competition") or m.get("tournament")),
            "country": name_of(m.get("country")),
            "league_id": None, "season": None, "home": home, "away": away, "kickoff": ko,
            "status": _status(m.get("status")),
            "home_score": _score(m.get("home_score") if "home_score" in m else m.get("homeScore")),
            "away_score": _score(m.get("away_score") if "away_score" in m else m.get("awayScore")),
        })
    return out
