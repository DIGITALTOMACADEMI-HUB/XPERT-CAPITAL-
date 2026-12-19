"""Client HTTP commun : cache en base, quota journalier par fournisseur, état de santé."""
import hashlib
import json
from datetime import timedelta

import requests

from ..db import get_setting, iso, now_iso, set_setting, utcnow


class ProviderError(Exception):
    pass


def _today():
    return utcnow().strftime("%Y-%m-%d")


def usage(db, provider):
    r = db.one("SELECT count FROM api_usage WHERE provider=? AND day=?", (provider, _today()))
    return r["count"] if r else 0


def _mark(db, provider, ok, err=""):
    import json as _j
    set_setting(db, f"provider_status:{provider}", _j.dumps({"ok": ok, "at": now_iso(), "error": err[:200]}))
    db.commit()


def get_json(db, provider, url, params=None, headers=None, ttl=900, daily_limit=100):
    key = hashlib.sha256(f"{provider}|{url}|{json.dumps(params, sort_keys=True)}".encode()).hexdigest()
    row = db.one("SELECT value, expires_at FROM api_cache WHERE key=?", (key,))
    if row and row["expires_at"] > now_iso():
        return json.loads(row["value"])
    if usage(db, provider) >= daily_limit:
        if row:
            return json.loads(row["value"])
        raise ProviderError("quota_reached")
    try:
        resp = requests.get(url, params=params, headers=headers or {}, timeout=12)
        db.execute("INSERT INTO api_usage(provider,day,count) VALUES(?,?,1) ON CONFLICT(provider,day) DO UPDATE SET count=api_usage.count+1",
                   (provider, _today()))
        resp.raise_for_status()
        data = resp.json()
    except Exception as exc:  # noqa
        _mark(db, provider, False, str(exc))
        if row:  # source de secours : dernière réponse connue
            return json.loads(row["value"])
        raise ProviderError("unavailable") from exc
    db.execute("INSERT INTO api_cache(key,value,expires_at) VALUES(?,?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value, expires_at=excluded.expires_at",
               (key, json.dumps(data), iso(utcnow() + timedelta(seconds=ttl))))
    db.commit()
    _mark(db, provider, True)
    return data


def provider_status(db, provider):
    raw = get_setting(db, f"provider_status:{provider}")
    return json.loads(raw) if raw else {"ok": None, "at": None, "error": ""}
