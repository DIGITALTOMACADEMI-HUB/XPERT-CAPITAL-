"""Sélection des meilleures rencontres du jour selon la qualité des données.
Retourne moins de 3 matchs (voire 0) si les données sont insuffisantes : jamais de remplissage forcé."""
MIN_QUALITY = 0.6
MAX_PICKS = 3
KEYS = ["home_for", "home_against", "away_for", "away_against", "form_home", "form_away", "h2h"]


def data_quality(m: dict) -> float:
    if "quality" in m:
        return m["quality"]
    return sum(1 for k in KEYS if m.get(k) not in (None, [], {})) / len(KEYS)


def score(m: dict) -> float:
    pred = m["prediction"]
    conf = max(pred.get("p_home", 0), pred.get("p_draw", 0), pred.get("p_away", 0))
    return data_quality(m) * 0.5 + conf * 0.3 + m.get("agreement", 0.5) * 0.2


def select_top(candidates: list) -> list:
    ok = [m for m in candidates if m.get("prediction") is not None and data_quality(m) >= MIN_QUALITY]
    ok.sort(key=score, reverse=True)
    return ok[:MAX_PICKS]
