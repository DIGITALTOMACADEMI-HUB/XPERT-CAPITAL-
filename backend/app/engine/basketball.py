"""Modèle basket : loi normale sur la différence de points à partir de moyennes réelles."""
from math import erf, sqrt
from typing import Optional


def _cdf(x: float) -> float:
    return 0.5 * (1 + erf(x / sqrt(2)))


def predict(home_pts_for: Optional[float], home_pts_against: Optional[float],
            away_pts_for: Optional[float], away_pts_against: Optional[float],
            home_adv: float = 2.5, sigma: float = 12.0) -> Optional[dict]:
    if None in (home_pts_for, home_pts_against, away_pts_for, away_pts_against):
        return None
    proj_home = (home_pts_for + away_pts_against) / 2 + home_adv / 2
    proj_away = (away_pts_for + home_pts_against) / 2 - home_adv / 2
    p_home = 1 - _cdf((0 - (proj_home - proj_away)) / sigma)
    total = proj_home + proj_away
    return {
        "p_home": round(p_home, 4), "p_away": round(1 - p_home, 4),
        "pick": "1" if p_home >= 0.5 else "2",
        "projected_score": {"home": round(proj_home, 1), "away": round(proj_away, 1)},
        "projected_total": round(total, 1),
    }
