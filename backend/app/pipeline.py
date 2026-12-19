"""Pipeline : récupération des matchs, calcul des analyses, sélection quotidienne, résultats, expirations."""
import json
import logging
from datetime import timedelta
from difflib import SequenceMatcher
from hashlib import sha1
from zoneinfo import ZoneInfo

from .access import notify
from .config import PRIORITY_LEAGUES
from .db import get_setting, iso, now_iso, parse_iso, set_setting, utcnow
from .engine import basketball, poisson, selection
from .providers import apifootball, basketlog, sportscore
from .providers.common import day_of, norm
from .providers.http import ProviderError

log = logging.getLogger("xpert")


def today(cfg):
    return utcnow().astimezone(ZoneInfo(cfg["APP_TIMEZONE"])).strftime("%Y-%m-%d")


def _similar(a, b):
    a, b = norm(a), norm(b)
    return a == b or SequenceMatcher(None, a, b).ratio() >= 0.82 or (len(a) > 3 and (a in b or b in a))


def _close_in_time(a, b, minutes=90):
    return abs((parse_iso(a) - parse_iso(b)).total_seconds()) <= minutes * 60


def upsert_match(db, cfg, m):
    day = day_of(m["kickoff"], cfg["APP_TIMEZONE"])
    mid = None
    for r in db.all("SELECT id, home, away, kickoff FROM matches WHERE sport=? AND day=?", (m["sport"], day)):
        if _close_in_time(r["kickoff"], m["kickoff"]) and _similar(r["home"], m["home"]) and _similar(r["away"], m["away"]):
            mid = r["id"]
            break
    if mid is None:
        mid = sha1(f"{m['sport']}|{day}|{norm(m['home'])}|{norm(m['away'])}".encode()).hexdigest()[:16]
    refs = {"af": None, "ss": None, "bl": None}
    refs[m["source"]] = m["ext_id"]
    db.execute(
        """INSERT INTO matches(id,sport,league,country,home,away,kickoff,day,status,home_score,away_score,af_id,af_league_id,af_season,ss_id,bl_id,updated_at)
           VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
           ON CONFLICT(id) DO UPDATE SET
             status=excluded.status,
             kickoff=excluded.kickoff,
             home_score=COALESCE(excluded.home_score, matches.home_score),
             away_score=COALESCE(excluded.away_score, matches.away_score),
             league=COALESCE(NULLIF(matches.league,''), excluded.league),
             country=COALESCE(NULLIF(matches.country,''), excluded.country),
             af_id=COALESCE(excluded.af_id, matches.af_id),
             af_league_id=COALESCE(excluded.af_league_id, matches.af_league_id),
             af_season=COALESCE(excluded.af_season, matches.af_season),
             ss_id=COALESCE(excluded.ss_id, matches.ss_id),
             bl_id=COALESCE(excluded.bl_id, matches.bl_id),
             updated_at=excluded.updated_at""",
        (mid, m["sport"], m.get("league") or "", m.get("country") or "", m["home"], m["away"], m["kickoff"], day,
         m["status"], m.get("home_score"), m.get("away_score"), refs["af"], m.get("league_id"), m.get("season"),
         refs["ss"], refs["bl"], now_iso()))
    return mid


def refresh_matches(cfg, db, dates=None):
    """Récupère les calendriers réels auprès des fournisseurs. Un fournisseur en panne n'arrête pas les autres."""
    dates = dates or [today(cfg)]
    report = {"matches": 0, "errors": []}
    batches = []
    for d in dates:
        for name, fn in (("apifootball", lambda: apifootball.fixtures(cfg, db, d)),
                         ("sportscore-football", lambda: sportscore.matches(cfg, db, "football", d)),
                         ("sportscore-basketball", lambda: sportscore.matches(cfg, db, "basketball", d))):
            try:
                batches.extend(fn())
            except ProviderError as exc:
                report["errors"].append(f"{name}:{exc}")
    try:
        bl = basketlog.predictions(cfg, db)
        batches.extend(bl)
        _store_bl(db, cfg, bl)
    except ProviderError as exc:
        report["errors"].append(f"basketlog:{exc}")
    for m in batches:
        upsert_match(db, cfg, m)
        report["matches"] += 1
    db.commit()
    return report


def _store_bl(db, cfg, bl):
    for p in bl:
        day = day_of(p["kickoff"], cfg["APP_TIMEZONE"])
        set_setting(db, f"bl:{day}:{norm(p['home'])}:{norm(p['away'])}",
                    json.dumps({k: p.get(k) for k in ("p_home", "proj_home", "proj_away")}))


# ---------- Analyses ----------
def _t(fr, en):
    return {"fr": fr, "en": en}


def _h2h_summary(pred):
    hid = pred.get("home_id")
    hw = aw = dr = 0
    for f in pred["h2h"]:
        if f["hg"] == f["ag"]:
            dr += 1
        elif (f["hg"] > f["ag"]) == (f["home_id"] == hid):
            hw += 1
        else:
            aw += 1
    return {"home_wins": hw, "away_wins": aw, "draws": dr, "matches": pred["h2h"]}


def _conf(p):
    return "high" if p >= 0.65 else "medium" if p >= 0.55 else "low"


def football_advice(res, home, away):
    cands = [
        ("1X2_" + res["pick_1x2"], res[{"1": "p_home", "X": "p_draw", "2": "p_away"}[res["pick_1x2"]]],
         {"1": f"Victoire {home}", "X": "Match nul", "2": f"Victoire {away}"}[res["pick_1x2"]],
         {"1": f"{home} wins", "X": "Draw", "2": f"{away} wins"}[res["pick_1x2"]]),
        ("OU_over", res["over"], f"Plus de {res['ou_line']} buts", f"Over {res['ou_line']} goals"),
        ("OU_under", res["under"], f"Moins de {res['ou_line']} buts", f"Under {res['ou_line']} goals"),
        ("BTTS_yes", res["btts_yes"], "Les deux équipes marquent : oui", "Both teams to score: yes"),
        ("BTTS_no", res["btts_no"], "Les deux équipes marquent : non", "Both teams to score: no"),
        ("DC_1X", res["p_home"] + res["p_draw"], f"Double chance 1X ({home} ou nul)", f"Double chance 1X ({home} or draw)"),
        ("DC_X2", res["p_away"] + res["p_draw"], f"Double chance X2 ({away} ou nul)", f"Double chance X2 ({away} or draw)"),
    ]
    best, used = [], set()
    for key, p, fr, en in sorted(cands, key=lambda c: c[1], reverse=True):
        fam = key.split("_")[0]
        if fam in used:
            continue
        used.add(fam)
        pc = round(p * 100)
        best.append({"market": _t(fr, en), "probability": round(p, 4), "confidence": _conf(p),
                     "justification": _t(f"Le modèle statistique estime cette issue à {pc} % à partir des moyennes de buts réelles de la saison.",
                                         f"The statistical model rates this outcome at {pc}% based on real season goal averages."),
                     "risk": _t("Estimation probabiliste, jamais une certitude : un résultat contraire reste possible. Aucune cote n'est fournie.",
                                "Probabilistic estimate, never a certainty: the opposite result remains possible. No odds are provided.")})
        if len(best) == 2:
            break
    return best


def build_football(match, pred_resp, injuries_list):
    pred = apifootball.parse_prediction(pred_resp)
    xg = poisson.expected_goals(pred["home_for"], pred["home_against"], pred["away_for"], pred["away_against"])
    if xg is None:
        return None
    res = poisson.predict(*xg)
    api = pred["api_percent"]
    agreement = 0.5
    if None not in api.values():
        api_pick = max(api, key=api.get)
        agreement = 1.0 if {"home": "1", "draw": "X", "away": "2"}[api_pick] == res["pick_1x2"] else 0.2
    quality_in = {**pred, "prediction": res}
    h2h = _h2h_summary(pred) if pred["h2h"] else None
    payload = {
        "sport": "football", "match": {k: match[k] for k in ("home", "away", "league", "kickoff")},
        "pick_1x2": res["pick_1x2"],
        "probabilities": {"home": res["p_home"], "draw": res["p_draw"], "away": res["p_away"]},
        "exact_scores": res["exact_scores"],
        "over_under": {"line": res["ou_line"], "over": res["over"], "under": res["under"]},
        "btts": {"yes": res["btts_yes"], "no": res["btts_no"]},
        "xg": {"home": res["xg_home"], "away": res["xg_away"]},
        "offense_defense": {"home_for": pred["home_for"], "home_against": pred["home_against"],
                            "away_for": pred["away_for"], "away_against": pred["away_against"]},
        "form": {"home": pred["form_home"], "away": pred["form_away"]},
        "h2h": h2h,
        "injuries": {"source": "API-Football", "items": injuries_list} if injuries_list is not None else None,
        "players": None,
        "model_agreement": agreement,
        "advice": football_advice(res, match["home"], match["away"]),
        "explanation": _t(
            f"Modèle de Poisson alimenté par les moyennes de buts réelles (domicile {pred['home_for']}/{pred['home_against']}, "
            f"extérieur {pred['away_for']}/{pred['away_against']}). Buts attendus : {res['xg_home']} - {res['xg_away']}.",
            f"Poisson model fed by real goal averages (home {pred['home_for']}/{pred['home_against']}, "
            f"away {pred['away_for']}/{pred['away_against']}). Expected goals: {res['xg_home']} - {res['xg_away']}."),
        "unavailable": ["players_top", "lineups"],
        "data_sources": ["API-Football"],
    }
    return payload, {**quality_in, "agreement": agreement}


def build_basketball(match, bl):
    if bl.get("p_home") is None or bl.get("proj_home") is None or bl.get("proj_away") is None:
        return None
    p = bl["p_home"]
    total = round(bl["proj_home"] + bl["proj_away"], 1)
    margin = round(bl["proj_home"] - bl["proj_away"], 1)
    pick = "1" if p >= 0.5 else "2"
    pw = max(p, 1 - p)
    winner = match["home"] if pick == "1" else match["away"]
    advice = [
        {"market": _t(f"Vainqueur : {winner}", f"Winner: {winner}"), "probability": round(pw, 4), "confidence": _conf(pw),
         "justification": _t(f"Probabilité de victoire estimée à {round(pw*100)} % par le modèle Basketlog.",
                             f"Win probability estimated at {round(pw*100)}% by the Basketlog model."),
         "risk": _t("Estimation probabiliste ; blessures de dernière minute possibles.", "Probabilistic estimate; late injuries are possible.")},
        {"market": _t(f"Total de points projeté : {total}", f"Projected total points: {total}"), "probability": None, "confidence": "low",
         "justification": _t("Ligne indicative issue des scores projetés, pas une cote de bookmaker.",
                             "Indicative line derived from projected scores, not a bookmaker line."),
         "risk": _t("Le total réel varie fortement selon le rythme de jeu.", "The actual total varies strongly with pace.")},
    ]
    payload = {
        "sport": "basketball", "match": {k: match[k] for k in ("home", "away", "league", "kickoff")},
        "pick_1x2": pick, "probabilities": {"home": round(p, 4), "away": round(1 - p, 4)},
        "projected_score": {"home": bl["proj_home"], "away": bl["proj_away"]}, "projected_margin": margin,
        "projected_total": total, "injuries": None, "players": None, "form": None, "h2h": None,
        "advice": advice,
        "explanation": _t("Prédiction issue du modèle statistique Basketlog (probabilité de victoire et scores projetés).",
                          "Prediction from the Basketlog statistical model (win probability and projected scores)."),
        "unavailable": ["injuries", "players", "form", "h2h", "exact_scores"],
        "data_sources": ["Basketlog (CC BY 4.0)"],
    }
    cand = {"prediction": {"p_home": p, "p_draw": 0, "p_away": 1 - p}, "quality": 0.7, "agreement": 0.5}
    return payload, cand


def run_selection(cfg, db, day=None):
    """Calcule les analyses des meilleurs candidats du jour et publie au maximum 3 sélections."""
    day = day or today(cfg)
    candidates = []
    now = now_iso()
    fb = db.all("SELECT * FROM matches WHERE day=? AND sport='football' AND status='upcoming' AND af_id IS NOT NULL AND kickoff>?", (day, now))
    fb.sort(key=lambda m: (PRIORITY_LEAGUES.index(m["af_league_id"]) if m["af_league_id"] in PRIORITY_LEAGUES else 99, m["kickoff"]))
    for m in fb[: cfg["ANALYSIS_CANDIDATES"]]:
        try:
            resp = apifootball.prediction(cfg, db, m["af_id"])
        except ProviderError:
            continue
        if not resp:
            continue
        built = build_football(m, resp, None)
        if built:
            candidates.append({"match": m, "payload": built[0], **built[1]})
    for m in db.all("SELECT * FROM matches WHERE day=? AND sport='basketball' AND status='upcoming' AND bl_id IS NOT NULL AND kickoff>?", (day, now)):
        raw = get_setting(db, f"bl:{day}:{norm(m['home'])}:{norm(m['away'])}")
        built = build_basketball(m, json.loads(raw)) if raw else None
        if built:
            candidates.append({"match": m, "payload": built[0], **built[1]})
    chosen = selection.select_top(candidates)
    db.execute("DELETE FROM analyses WHERE day=? AND correct IS NULL", (day,))
    for c in chosen:
        if c["match"]["sport"] == "football" and c["match"]["af_id"]:
            try:  # blessures : uniquement depuis la source, jamais déduites
                c["payload"]["injuries"] = {"source": "API-Football", "items": apifootball.injuries(cfg, db, c["match"]["af_id"])}
            except ProviderError:
                c["payload"]["injuries"] = None
        db.execute("INSERT INTO analyses(match_id,day,sport,score,payload,created_at,pick) VALUES(?,?,?,?,?,?,?) "
                   "ON CONFLICT(match_id) DO UPDATE SET payload=excluded.payload, score=excluded.score, pick=excluded.pick",
                   (c["match"]["id"], day, c["match"]["sport"], selection.score(c), json.dumps(c["payload"]), now_iso(), c["payload"]["pick_1x2"]))
    if chosen:
        set_setting(db, f"daily_status:{day}", "ok")
        notify(db, "Nouvelles analyses disponibles / New analyses available",
               f"{len(chosen)} analyse(s) complète(s) publiée(s) pour aujourd'hui.\n{len(chosen)} full analysis(es) published for today.",
               "analysis", dedupe=f"analysis:{day}", sent_by="system")
    else:
        set_setting(db, f"daily_status:{day}", "insufficient")
    set_setting(db, "last_selection_day", day)
    db.commit()
    return len(chosen)


def update_results(cfg, db):
    """Met à jour les scores réels et l'historique de réussite des prédictions."""
    refresh_matches(cfg, db, [today(cfg)])
    pending = db.all("SELECT a.match_id, a.pick, m.home_score, m.away_score, m.status FROM analyses a JOIN matches m ON m.id=a.match_id "
                     "WHERE a.correct IS NULL AND m.status='finished' AND m.home_score IS NOT NULL AND m.away_score IS NOT NULL")
    for r in pending:
        actual = "1" if r["home_score"] > r["away_score"] else "2" if r["home_score"] < r["away_score"] else "X"
        db.execute("UPDATE analyses SET correct=? WHERE match_id=?", (1 if actual == r["pick"] else 0, r["match_id"]))
    db.commit()
    return len(pending)


def check_expirations(db):
    """Prévient les utilisateurs dont l'accès expire dans moins de 3 jours (une seule fois par échéance)."""
    limit = iso(utcnow() + timedelta(days=3))
    now = now_iso()
    n = 0
    rows = db.all("""SELECT u.id, u.email, COALESCE(g.expires_override, t.expires_at) AS exp FROM grants g
                     JOIN tokens t ON t.id=g.token_id JOIN users u ON u.id=g.user_id
                     WHERE t.is_active=1 AND COALESCE(g.expires_override, t.expires_at) IS NOT NULL""")
    for r in rows:
        if now < r["exp"] <= limit:
            if notify(db, "Votre accès expire bientôt / Your access expires soon",
                      f"Votre accès expire le {r['exp'][:10]}.\nYour access expires on {r['exp'][:10]}.", "expiry",
                      user_id=r["id"], dedupe=f"exp:{r['id']}:{r['exp'][:10]}", sent_by="system"):
                n += 1
    db.commit()
    return n


def tick(cfg, db):
    """Appelé périodiquement par le planificateur."""
    out = {}
    day = today(cfg)
    out["refresh"] = refresh_matches(cfg, db)
    local_hour = utcnow().astimezone(ZoneInfo(cfg["APP_TIMEZONE"])).hour
    if get_setting(db, "last_selection_day") != day and local_hour >= cfg["SELECTION_HOUR"]:
        out["selected"] = run_selection(cfg, db, day)
    out["results"] = update_results(cfg, db)
    out["expiring"] = check_expirations(db)
    return out
