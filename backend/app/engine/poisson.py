"""Moteur statistique Poisson (football) : calcule 1X2, scores exacts, Over/Under, BTTS
à partir de moyennes de buts RÉELLES fournies par les API. Aucune donnée inventée :
si les entrées manquent, la fonction renvoie None."""
from math import exp, factorial
from typing import Optional

MAX_GOALS = 8


def _pmf(lam: float, k: int) -> float:
    return exp(-lam) * lam ** k / factorial(k)


def expected_goals(home_for: Optional[float], home_against: Optional[float],
                   away_for: Optional[float], away_against: Optional[float],
                   league_home_avg: float = 1.45, league_away_avg: float = 1.15):
    """Force attaque/défense relative à la moyenne de ligue (modèle Dixon-Coles simplifié)."""
    if None in (home_for, home_against, away_for, away_against):
        return None
    if min(home_for, home_against, away_for, away_against) < 0:
        return None
    lam_home = (home_for / league_home_avg) * (away_against / league_home_avg) * league_home_avg
    lam_away = (away_for / league_away_avg) * (home_against / league_away_avg) * league_away_avg
    return max(lam_home, 0.05), max(lam_away, 0.05)


def predict(lam_home: float, lam_away: float, ou_line: float = 2.5) -> dict:
    grid = {}
    for h in range(MAX_GOALS + 1):
        for a in range(MAX_GOALS + 1):
            grid[(h, a)] = _pmf(lam_home, h) * _pmf(lam_away, a)
    total = sum(grid.values())
    grid = {k: v / total for k, v in grid.items()}
    home = sum(p for (h, a), p in grid.items() if h > a)
    draw = sum(p for (h, a), p in grid.items() if h == a)
    away = sum(p for (h, a), p in grid.items() if h < a)
    over = sum(p for (h, a), p in grid.items() if h + a > ou_line)
    btts = sum(p for (h, a), p in grid.items() if h > 0 and a > 0)
    top = sorted(grid.items(), key=lambda kv: kv[1], reverse=True)[:2]
    pick = max((("1", home), ("X", draw), ("2", away)), key=lambda x: x[1])[0]
    return {
        "p_home": round(home, 4), "p_draw": round(draw, 4), "p_away": round(away, 4),
        "pick_1x2": pick,
        "exact_scores": [{"score": f"{h}-{a}", "probability": round(p, 4)} for (h, a), p in top],
        "over": round(over, 4), "under": round(1 - over, 4), "ou_line": ou_line,
        "btts_yes": round(btts, 4), "btts_no": round(1 - btts, 4),
        "xg_home": round(lam_home, 2), "xg_away": round(lam_away, 2),
    }
