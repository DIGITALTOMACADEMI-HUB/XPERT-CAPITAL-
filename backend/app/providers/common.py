import re
import unicodedata
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from ..db import FMT

STOP = {"fc", "cf", "ac", "as", "sc", "afc", "cd", "ud", "sk", "fk", "bk", "club", "de", "the"}


def norm(name):
    s = unicodedata.normalize("NFKD", name or "").encode("ascii", "ignore").decode().lower()
    s = re.sub(r"[^a-z0-9 ]", " ", s)
    return " ".join(w for w in s.split() if w not in STOP)


def name_of(x):
    if isinstance(x, dict):
        return str(x.get("name") or x.get("title") or x.get("short_name") or "").strip()
    return str(x or "").strip()


def to_iso(v):
    """Epoch (s/ms) ou ISO 8601 -> ISO UTC 'Z'. None si illisible."""
    if v in (None, ""):
        return None
    try:
        if isinstance(v, (int, float)) or (isinstance(v, str) and v.isdigit()):
            n = float(v)
            if n > 1e11:
                n /= 1000
            return datetime.fromtimestamp(n, tz=timezone.utc).strftime(FMT)
        d = datetime.fromisoformat(str(v).replace("Z", "+00:00"))
        if d.tzinfo is None:
            d = d.replace(tzinfo=timezone.utc)
        return d.astimezone(timezone.utc).strftime(FMT)
    except Exception:
        return None


def day_of(iso_utc, tz):
    d = datetime.strptime(iso_utc, FMT).replace(tzinfo=timezone.utc)
    return d.astimezone(ZoneInfo(tz)).strftime("%Y-%m-%d")


def to_int(v):
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


def to_float(v):
    try:
        return float(str(v).replace("%", "").strip())
    except (TypeError, ValueError):
        return None


def items_of(data, keys=("matches", "data", "results", "events", "predictions", "fixtures", "response")):
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        for k in keys:
            if isinstance(data.get(k), list):
                return data[k]
    return []
