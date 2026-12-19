"""Basketlog public basketball predictions API (CC BY 4.0).

Predictions are used only when the source supplies both probabilities and
projected scores. Missing values remain None; this module never fabricates data.
"""
from datetime import datetime, timezone

from .common import items_of, name_of, to_float, to_iso
from .http import get_json

BASE = "https://basketlog-app.com/api/v1/predictions"
SOURCE_URL = "https://basketlog-app.com"
DAILY_LIMIT = 200


def _probability(value):
    p = to_float(value)
    if p is None:
        return None
    # The API documents probabilities on a 0..1 scale; tolerate percentages.
    if 1 < p <= 100:
        p /= 100
    return round(p, 4) if 0 <= p <= 1 else None


def predictions(cfg, db):
    """Return normalized predictions for upcoming basketball fixtures."""
    if not cfg.get("BASKETLOG_ENABLED", True):
        return []
    date = datetime.now(timezone.utc).strftime("%Y%m%d")
    data = get_json(db, "basketlog", BASE, {"date": date}, ttl=600,
                    daily_limit=DAILY_LIMIT)
    out = []
    for item in items_of(data, keys=("games", "matches", "data", "predictions", "results")):
        if not isinstance(item, dict):
            continue
        home = name_of(item.get("home") or item.get("home_team") or item.get("homeTeam"))
        away = name_of(item.get("away") or item.get("away_team") or item.get("awayTeam"))
        kickoff = None
        for key in ("tipoff", "date", "start_at", "start_time", "kickoff"):
            kickoff = to_iso(item.get(key))
            if kickoff:
                break
        if not home or not away or not kickoff:
            continue

        projected = item.get("projected_score") or item.get("projectedScore") or {}
        if not isinstance(projected, dict):
            projected = {}
        p_home = _probability(item.get("home_win_probability", item.get("p_home")))
        p_away = _probability(item.get("away_win_probability", item.get("p_away")))
        proj_home = to_float(projected.get("home", item.get("proj_home")))
        proj_away = to_float(projected.get("away", item.get("proj_away")))
        out.append({
            "source": "bl",
            "ext_id": str(item.get("id") or f"{home}-{away}-{kickoff}"),
            "sport": "basketball", "league": name_of(item.get("league") or item.get("competition")),
            "country": name_of(item.get("country")), "league_id": None, "season": None,
            "home": home, "away": away, "kickoff": kickoff,
            "status": "finished" if str(item.get("status", "")).lower() in ("finished", "final", "ft") else "upcoming",
            "home_score": None, "away_score": None,
            "p_home": p_home, "p_away": p_away,
            "proj_home": proj_home, "proj_away": proj_away,
            "url": item.get("url") if isinstance(item.get("url"), str) else None,
        })
    return out
