import sqlite3
from datetime import datetime, timezone

FMT = "%Y-%m-%dT%H:%M:%SZ"


def utcnow():
    return datetime.now(timezone.utc)


def iso(dt):
    return dt.astimezone(timezone.utc).strftime(FMT)


def now_iso():
    return iso(utcnow())


def parse_iso(s):
    return datetime.strptime(s, FMT).replace(tzinfo=timezone.utc)


class DB:
    """Couche minimale compatible SQLite (dev/tests) et PostgreSQL (production)."""

    def __init__(self, url):
        self.pg = url.startswith(("postgres://", "postgresql://"))
        if self.pg:
            import psycopg2
            import psycopg2.extras
            if url.startswith("postgres://"):
                url = "postgresql://" + url[len("postgres://"):]
            self.conn = psycopg2.connect(url)
            self._factory = psycopg2.extras.RealDictCursor
        else:
            path = url.replace("sqlite:///", "", 1)
            self.conn = sqlite3.connect(path, timeout=30)
            self.conn.row_factory = sqlite3.Row
            self.conn.execute("PRAGMA foreign_keys=ON")

    def _cur(self):
        return self.conn.cursor(cursor_factory=self._factory) if self.pg else self.conn.cursor()

    def execute(self, sql, params=()):
        cur = self._cur()
        cur.execute(sql.replace("?", "%s") if self.pg else sql, tuple(params))
        return cur

    def one(self, sql, params=()):
        r = self.execute(sql, params).fetchone()
        return dict(r) if r else None

    def all(self, sql, params=()):
        return [dict(r) for r in self.execute(sql, params).fetchall()]

    def insert(self, sql, params=()):
        if self.pg:
            cur = self.execute(sql + " RETURNING id", params)
            return cur.fetchone()["id"]
        return self.execute(sql, params).lastrowid

    def commit(self):
        self.conn.commit()

    def rollback(self):
        self.conn.rollback()

    def close(self):
        try:
            self.conn.close()
        except Exception:
            pass


SCHEMA = """
CREATE TABLE IF NOT EXISTS users(
 id {pk}, email TEXT NOT NULL UNIQUE, canon TEXT NOT NULL UNIQUE, password_hash TEXT NOT NULL,
 is_verified INTEGER NOT NULL DEFAULT 0, is_blocked INTEGER NOT NULL DEFAULT 0, is_suspended INTEGER NOT NULL DEFAULT 0,
 code_hash TEXT, code_expires TEXT, code_attempts INTEGER NOT NULL DEFAULT 0, code_sent_at TEXT, code_purpose TEXT,
 created_at TEXT NOT NULL, last_login TEXT);
CREATE TABLE IF NOT EXISTS tokens(
 id {pk}, name TEXT NOT NULL, token_hash TEXT NOT NULL UNIQUE, token_hint TEXT NOT NULL,
 email TEXT, is_general INTEGER NOT NULL DEFAULT 0, expires_at TEXT, is_active INTEGER NOT NULL DEFAULT 1,
 created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS grants(
 id {pk}, user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
 token_id INTEGER NOT NULL REFERENCES tokens(id) ON DELETE CASCADE,
 activated_at TEXT NOT NULL, expires_override TEXT, UNIQUE(user_id, token_id));
CREATE TABLE IF NOT EXISTS matches(
 id TEXT PRIMARY KEY, sport TEXT NOT NULL, league TEXT, country TEXT, home TEXT NOT NULL, away TEXT NOT NULL,
 kickoff TEXT NOT NULL, day TEXT NOT NULL, status TEXT NOT NULL, home_score INTEGER, away_score INTEGER,
 af_id TEXT, af_league_id INTEGER, af_season INTEGER, ss_id TEXT, bl_id TEXT, updated_at TEXT);
CREATE INDEX IF NOT EXISTS idx_matches_day ON matches(day, sport);
CREATE TABLE IF NOT EXISTS analyses(
 match_id TEXT PRIMARY KEY REFERENCES matches(id) ON DELETE CASCADE, day TEXT NOT NULL,
 sport TEXT NOT NULL, score REAL NOT NULL, payload TEXT NOT NULL, created_at TEXT NOT NULL,
 pick TEXT, correct INTEGER);
CREATE INDEX IF NOT EXISTS idx_analyses_day ON analyses(day);
CREATE TABLE IF NOT EXISTS notifications(
 id {pk}, user_id INTEGER REFERENCES users(id) ON DELETE CASCADE, title TEXT NOT NULL, message TEXT NOT NULL,
 type TEXT NOT NULL DEFAULT 'info', dedupe TEXT UNIQUE, created_at TEXT NOT NULL, sent_by TEXT);
CREATE TABLE IF NOT EXISTS notification_reads(
 user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
 notification_id INTEGER NOT NULL REFERENCES notifications(id) ON DELETE CASCADE,
 PRIMARY KEY(user_id, notification_id));
CREATE TABLE IF NOT EXISTS access_log(
 id {pk}, user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE, match_id TEXT NOT NULL, at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS admin_log(id {pk}, action TEXT NOT NULL, detail TEXT, ip TEXT, at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS api_cache(key TEXT PRIMARY KEY, value TEXT NOT NULL, expires_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS api_usage(provider TEXT NOT NULL, day TEXT NOT NULL, count INTEGER NOT NULL DEFAULT 0, PRIMARY KEY(provider, day));
CREATE TABLE IF NOT EXISTS rate_events(id {pk}, k TEXT NOT NULL, at TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS idx_rate ON rate_events(k, at);
"""


def init_schema(db):
    pk = "SERIAL PRIMARY KEY" if db.pg else "INTEGER PRIMARY KEY AUTOINCREMENT"
    for stmt in SCHEMA.format(pk=pk).split(";"):
        if stmt.strip():
            db.execute(stmt)
    db.commit()


def get_setting(db, key, default=None):
    r = db.one("SELECT value FROM settings WHERE key=?", (key,))
    return r["value"] if r else default


def set_setting(db, key, value):
    db.execute("INSERT INTO settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (key, value))
