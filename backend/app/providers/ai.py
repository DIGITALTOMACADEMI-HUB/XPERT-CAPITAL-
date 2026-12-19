"""Analyse IA gratuite via Groq (Llama)."""
import logging
import requests

log = logging.getLogger("xpert")

GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"


def analyze_match(cfg, match, stats_summary):
    """Retourne un texte d'analyse ou None si désactivé / erreur."""
    if not cfg.get("AI_ENABLED") or not cfg.get("GROQ_API_KEY"):
        return None

    prompt = (
        "Tu es un analyste sportif professionnel. Analyse ce match de manière concise, "
        "factuelle et prudente (maximum 120 mots). N'invente aucun chiffre.\n\n"
        f"Match : {match.get('home')} vs {match.get('away')}\n"
        f"Compétition : {match.get('league', 'N/A')}\n"
        f"Coup d'envoi : {match.get('kickoff', 'N/A')}\n"
        f"Résumé statistique : {stats_summary}\n\n"
        "Donne une analyse courte en français : points forts/faibles, éléments clés et niveau de confiance."
    )

    try:
        resp = requests.post(
            GROQ_URL,
            headers={
                "Authorization": f"Bearer {cfg['GROQ_API_KEY']}",
                "Content-Type": "application/json",
            },
            json={
                "model": cfg.get("AI_MODEL", "llama-3.1-8b-instant"),
                "messages": [{"role": "user", "content": prompt}],
                "temperature": 0.4,
                "max_tokens": 350,
            },
            timeout=30,
        )
        resp.raise_for_status()
        data = resp.json()
        return data["choices"][0]["message"]["content"].strip()
    except Exception as e:
        log.warning("AI analysis failed: %s", e)
        return None