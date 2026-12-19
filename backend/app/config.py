import os


def load(overrides=None):
    e = os.environ
    cfg = {
        "SECRET_KEY": e.get("SECRET_KEY", ""),
        "DATABASE_URL": e.get("DATABASE_URL", "sqlite:///./xpert.db"),
        "APP_TIMEZONE": e.get("APP_TIMEZONE", "Africa/Douala"),
        "PRODUCTION": e.get("FLASK_ENV", "production") == "production",
        "ADMIN_INITIAL_CODE": e.get("ADMIN_INITIAL_CODE", ""),
        "SMTP_HOST": e.get("SMTP_HOST", ""),
        "SMTP_PORT": int(e.get("SMTP_PORT", "587")),
        "SMTP_USER": e.get("SMTP_USER", ""),
        "SMTP_PASSWORD": e.get("SMTP_PASSWORD", ""),
        "SMTP_FROM": e.get("SMTP_FROM", ""),
        "API_FOOTBALL_KEY": e.get("API_FOOTBALL_KEY", ""),
        "API_FOOTBALL_DAILY_LIMIT": int(e.get("API_FOOTBALL_DAILY_LIMIT", "90")),
        "SPORTSCORE_ENABLED": e.get("SPORTSCORE_ENABLED", "1") == "1",
        "SPORTSCORE_DAILY_LIMIT": int(e.get("SPORTSCORE_DAILY_LIMIT", "8000")),
        "BASKETLOG_ENABLED": e.get("BASKETLOG_ENABLED", "1") == "1",
        "ANALYSIS_CANDIDATES": int(e.get("ANALYSIS_CANDIDATES", "8")),
        "ENABLE_SCHEDULER": e.get("ENABLE_SCHEDULER", "1") == "1",
        "TRUSTED_PROXIES": int(e.get("TRUSTED_PROXIES", "1")),
        "FRONTEND_DIST": e.get("FRONTEND_DIST", ""),
        "SELECTION_HOUR": int(e.get("SELECTION_HOUR", "7")),
        # IA gratuite (Groq)
        "GROQ_API_KEY": e.get("GROQ_API_KEY", ""),
        "AI_ENABLED": e.get("AI_ENABLED", "1") == "1",
        "AI_MODEL": e.get("AI_MODEL", "llama-3.1-8b-instant"),
    }
    if overrides:
        cfg.update(overrides)
    return cfg


DEFAULT_SETTINGS = {
    "telegram1": "https://t.me/score_analys",
    "telegram2": "https://t.me/score_master1",
    "whatsapp": "+237654145540",
    "telegram_contact": "@Scotpro3",
}

PRIORITY_LEAGUES = [39, 140, 135, 78, 61, 2, 3, 848, 94, 88, 71, 253]