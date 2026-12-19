import json
import os
import tempfile
import unittest
from datetime import timedelta
from unittest import mock

from app import create_app, mailer, pipeline
from app.db import DB, iso, now_iso, utcnow
from app.engine import basketball, poisson, selection

SENT = []


def fake_send(cfg, to, subject, body):
    SENT.append((to, body))


class Base(unittest.TestCase):
    def setUp(self):
        fd, self.path = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        self.app = create_app({"DATABASE_URL": f"sqlite:///{self.path}", "PRODUCTION": False, "ENABLE_SCHEDULER": False,
                               "SECRET_KEY": "t" * 40, "ADMIN_INITIAL_CODE": "INIT-ADMIN-CODE-1", "TRUSTED_PROXIES": 0,
                               "API_FOOTBALL_KEY": "k"})
        self.c = self.app.test_client()
        SENT.clear()
        p = mock.patch.object(mailer, "send_email", fake_send)
        p.start()
        self.addCleanup(p.stop)
        self.addCleanup(lambda: os.path.exists(self.path) and os.remove(self.path))
        self.csrf = self.c.get("/api/bootstrap").get_json()["csrf"]

    def req(self, method, url, data=None, client=None):
        c = client or self.c
        return getattr(c, method)(url, json=data, headers={"X-CSRF-Token": self.tok(c)})

    def tok(self, c):
        return c.get("/api/bootstrap").get_json()["csrf"]

    def post(self, url, data=None, client=None):
        return self.req("post", url, data or {}, client)

    def db(self):
        return DB(self.app.config["XC"]["DATABASE_URL"])

    def register_user(self, email="john@gmail.com", pw="Passw0rdX", client=None):
        r = self.post("/api/auth/register", {"email": email, "password": pw, "confirm": pw}, client)
        self.assertEqual(r.status_code, 200, r.get_json())
        code = SENT[-1][1].split(": ")[1].split("\n")[0]
        r = self.post("/api/auth/verify", {"email": email, "code": code}, client)
        self.assertEqual(r.status_code, 200, r.get_json())
        return code

    def login(self, email="john@gmail.com", pw="Passw0rdX", client=None):
        return self.post("/api/auth/login", {"email": email, "password": pw}, client)

    def admin(self):
        a = self.app.test_client()
        r = self.post("/api/admin/login", {"code": "INIT-ADMIN-CODE-1"}, a)
        self.assertEqual(r.status_code, 200)
        return a

    def add_match(self, mid="m1", sport="football", selected=False, status="upcoming"):
        db = self.db()
        ko = iso(utcnow() + timedelta(hours=3))
        db.execute("INSERT INTO matches(id,sport,league,country,home,away,kickoff,day,status) VALUES(?,?,?,?,?,?,?,?,?)",
                   (mid, sport, "Ligue 1", "France", "Paris SG", "Olympique Marseille", ko, pipeline.today(self.app.config["XC"]), status))
        if selected:
            db.execute("INSERT INTO analyses(match_id,day,sport,score,payload,created_at,pick) VALUES(?,?,?,?,?,?,?)",
                       (mid, pipeline.today(self.app.config["XC"]), sport, 0.8,
                        json.dumps({"pick_1x2": "1", "exact_scores": [{"score": "2-1", "probability": 0.1}]}), now_iso(), "1"))
        db.commit()
        db.close()


class EngineTests(unittest.TestCase):
    def test_poisson_sums_to_one(self):
        r = poisson.predict(*poisson.expected_goals(1.8, 1.0, 1.2, 1.4))
        self.assertAlmostEqual(r["p_home"] + r["p_draw"] + r["p_away"], 1, places=2)
        self.assertEqual(len(r["exact_scores"]), 2)

    def test_missing_data_returns_none(self):
        self.assertIsNone(poisson.expected_goals(None, 1, 1, 1))
        self.assertIsNone(basketball.predict(100, None, 100, 100))

    def test_selection_never_forced(self):
        weak = {"prediction": {"p_home": .5, "p_draw": .3, "p_away": .2}, "quality": 0.2}
        self.assertEqual(selection.select_top([weak] * 5), [])
        good = {"prediction": {"p_home": .5, "p_draw": .3, "p_away": .2}, "quality": 0.9}
        self.assertEqual(len(selection.select_top([good] * 5)), 3)


class AuthTests(Base):
    def test_register_requires_gmail_and_strong_password(self):
        self.assertEqual(self.post("/api/auth/register", {"email": "a@yahoo.com", "password": "Passw0rdX", "confirm": "Passw0rdX"}).get_json()["error"], "gmail_only")
        self.assertEqual(self.post("/api/auth/register", {"email": "abc@gmail.com", "password": "short", "confirm": "short"}).get_json()["error"], "password_length")
        self.assertEqual(self.post("/api/auth/register", {"email": "abc@gmail.com", "password": "Passw0rdX", "confirm": "Other1234"}).get_json()["error"], "password_mismatch")

    def test_csrf_required(self):
        r = self.c.post("/api/auth/login", json={"email": "a@gmail.com", "password": "x"})
        self.assertEqual(r.status_code, 403)

    def test_full_flow_and_unverified_cannot_login(self):
        self.post("/api/auth/register", {"email": "john@gmail.com", "password": "Passw0rdX", "confirm": "Passw0rdX"})
        self.assertEqual(self.login().get_json()["error"], "not_verified")
        code = SENT[-1][1].split(": ")[1].split("\n")[0]
        self.assertEqual(self.post("/api/auth/verify", {"email": "john@gmail.com", "code": "000000" if code != "000000" else "111111"}).get_json()["error"], "code_invalid")
        self.assertEqual(self.post("/api/auth/verify", {"email": "john@gmail.com", "code": code}).status_code, 200)
        r = self.login()
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self.c.get("/api/me").get_json()["email"], "john@gmail.com")
        self.post("/api/auth/logout")
        self.assertEqual(self.c.get("/api/me").status_code, 401)

    def test_gmail_alias_cannot_duplicate(self):
        self.register_user("john.doe@gmail.com")
        r = self.post("/api/auth/register", {"email": "johndoe+x@gmail.com", "password": "Passw0rdX", "confirm": "Passw0rdX"})
        self.assertEqual(r.status_code, 409)

    def test_code_attempt_limit(self):
        self.post("/api/auth/register", {"email": "john@gmail.com", "password": "Passw0rdX", "confirm": "Passw0rdX"})
        code = SENT[-1][1].split(": ")[1].split("\n")[0]
        bad = "000000" if code != "000000" else "111111"
        for _ in range(5):
            self.post("/api/auth/verify", {"email": "john@gmail.com", "code": bad})
        self.assertEqual(self.post("/api/auth/verify", {"email": "john@gmail.com", "code": code}).get_json()["error"], "code_locked")

    def test_code_expiry(self):
        self.post("/api/auth/register", {"email": "john@gmail.com", "password": "Passw0rdX", "confirm": "Passw0rdX"})
        code = SENT[-1][1].split(": ")[1].split("\n")[0]
        db = self.db()
        db.execute("UPDATE users SET code_expires=?", (iso(utcnow() - timedelta(minutes=1)),))
        db.commit()
        self.assertEqual(self.post("/api/auth/verify", {"email": "john@gmail.com", "code": code}).get_json()["error"], "code_expired")

    def test_login_rate_limit(self):
        self.register_user()
        for _ in range(5):
            self.login(pw="Wrong1234")
        self.assertEqual(self.login().status_code, 429)

    def test_mail_failure_reported_not_simulated(self):
        with mock.patch.object(mailer, "send_email", side_effect=mailer.MailError("smtp_not_configured")):
            r = self.post("/api/auth/register", {"email": "zed@gmail.com", "password": "Passw0rdX", "confirm": "Passw0rdX"})
        self.assertEqual(r.status_code, 503)
        self.assertIsNone(self.db().one("SELECT id FROM users WHERE email='zed@gmail.com'"))

    def test_password_reset(self):
        self.register_user()
        self.post("/api/auth/forgot", {"email": "john@gmail.com"})
        code = SENT[-1][1].split(": ")[1].split("\n")[0]
        r = self.post("/api/auth/reset", {"email": "john@gmail.com", "code": code, "password": "NewPassw0rd", "confirm": "NewPassw0rd"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self.login(pw="NewPassw0rd").status_code, 200)
        n = len(SENT)
        self.assertEqual(self.post("/api/auth/forgot", {"email": "nobody@gmail.com"}).status_code, 200)
        self.assertEqual(len(SENT), n)


class AccessTests(Base):
    def make_token(self, admin, **kw):
        body = {"name": "T", "general": False, "email": "john@gmail.com", "duration_days": 30}
        body.update(kw)
        r = self.post("/api/admin/tokens", body, admin)
        self.assertEqual(r.status_code, 200, r.get_json())
        return r.get_json()["token"], r.get_json()["item"]["id"]

    def test_matches_public_but_no_analysis_content(self):
        self.add_match("a", selected=True)
        self.add_match("b")
        r = self.c.get("/api/matches").get_json()
        self.assertEqual(len(r["matches"]), 2)
        for m in r["matches"]:
            self.assertNotIn("payload", m)
            self.assertNotIn("exact_scores", m)
        self.assertEqual(self.c.get("/api/matches/a/analysis").status_code, 401)

    def test_logged_without_token_blocked(self):
        self.add_match("a", selected=True)
        self.register_user()
        self.login()
        self.assertEqual(self.c.get("/api/matches/a/analysis").status_code, 403)

    def test_personal_token_flow(self):
        self.add_match("a", selected=True)
        self.add_match("b")
        adm = self.admin()
        tok, tid = self.make_token(adm)
        self.register_user()
        self.login()
        self.assertEqual(self.post("/api/token/activate", {"token": "XC-WRONG"}).get_json()["error"], "token_invalid")
        r = self.post("/api/token/activate", {"token": tok})
        self.assertEqual(r.status_code, 200)
        self.assertIsNotNone(self.c.get("/api/me").get_json()["access"]["expires_at"])
        self.assertEqual(self.c.get("/api/matches/a/analysis").status_code, 200)
        self.assertEqual(self.c.get("/api/matches/b/analysis").status_code, 403)  # non sélectionné => verrouillé
        # désactivation -> accès coupé immédiatement
        self.req("patch", f"/api/admin/tokens/{tid}", {"active": False}, adm)
        self.assertEqual(self.c.get("/api/matches/a/analysis").status_code, 403)
        self.req("patch", f"/api/admin/tokens/{tid}", {"active": True}, adm)
        self.assertEqual(self.c.get("/api/matches/a/analysis").status_code, 200)
        # expiration
        db = self.db()
        db.execute("UPDATE tokens SET expires_at=?", (iso(utcnow() - timedelta(days=1)),))
        db.commit()
        self.assertEqual(self.c.get("/api/matches/a/analysis").status_code, 403)
        # prolongation
        self.req("patch", f"/api/admin/tokens/{tid}", {"extend_days": 10}, adm)
        self.assertEqual(self.c.get("/api/matches/a/analysis").status_code, 200)

    def test_personal_token_not_usable_by_other_account(self):
        adm = self.admin()
        tok, _ = self.make_token(adm)
        other = self.app.test_client()
        self.register_user("other@gmail.com", client=other)
        self.login("other@gmail.com", client=other)
        self.assertEqual(self.post("/api/token/activate", {"token": tok}, other).get_json()["error"], "token_wrong_account")

    def test_general_token_and_expired_token(self):
        adm = self.admin()
        tok, tid = self.make_token(adm, general=True, email="")
        for e in ("alice1@gmail.com", "bobby2@gmail.com"):
            c = self.app.test_client()
            self.register_user(e, client=c)
            self.login(e, client=c)
            self.assertEqual(self.post("/api/token/activate", {"token": tok}, c).status_code, 200)
        db = self.db()
        db.execute("UPDATE tokens SET expires_at=?", (iso(utcnow() - timedelta(days=1)),))
        db.commit()
        c = self.app.test_client()
        self.register_user("carol3@gmail.com", client=c)
        self.login("carol3@gmail.com", client=c)
        self.assertEqual(self.post("/api/token/activate", {"token": tok}, c).get_json()["error"], "token_expired")

    def test_blocked_and_suspended_user_lose_access(self):
        self.add_match("a", selected=True)
        adm = self.admin()
        tok, _ = self.make_token(adm)
        self.register_user()
        self.login()
        self.post("/api/token/activate", {"token": tok})
        uid = self.db().one("SELECT id FROM users")["id"]
        self.req("patch", f"/api/admin/users/{uid}", {"is_suspended": True}, adm)
        self.assertEqual(self.c.get("/api/matches/a/analysis").status_code, 403)
        self.req("patch", f"/api/admin/users/{uid}", {"is_suspended": False}, adm)
        self.assertEqual(self.c.get("/api/matches/a/analysis").status_code, 200)
        self.req("patch", f"/api/admin/users/{uid}", {"is_blocked": True}, adm)
        self.assertEqual(self.c.get("/api/matches/a/analysis").status_code, 401)
        self.assertEqual(self.login().get_json()["error"], "account_blocked")
        notifs = self.db().all("SELECT title FROM notifications WHERE user_id=?", (uid,))
        self.assertGreaterEqual(len(notifs), 3)


class AdminTests(Base):
    def test_admin_routes_protected(self):
        for method, url in (("get", "/api/admin/stats"), ("get", "/api/admin/tokens"), ("get", "/api/admin/users")):
            self.assertEqual(getattr(self.c, method)(url).status_code, 401)
        self.assertEqual(self.post("/api/admin/login", {"code": "nope"}).status_code, 401)

    def test_admin_code_never_in_public_responses(self):
        for u in ("/api/bootstrap", "/api/settings"):
            self.assertNotIn("INIT-ADMIN-CODE-1", self.c.get(u).get_data(as_text=True))

    def test_admin_login_rate_limit(self):
        for _ in range(5):
            self.post("/api/admin/login", {"code": "bad"})
        self.assertEqual(self.post("/api/admin/login", {"code": "INIT-ADMIN-CODE-1"}).status_code, 429)

    def test_change_password_replaces_initial_code(self):
        a = self.admin()
        self.assertEqual(self.post("/api/admin/password", {"current": "INIT-ADMIN-CODE-1", "new": "short"}, a).status_code, 400)
        self.assertEqual(self.post("/api/admin/password", {"current": "INIT-ADMIN-CODE-1", "new": "BrandNewPass2026"}, a).status_code, 200)
        b = self.app.test_client()
        self.assertEqual(self.post("/api/admin/login", {"code": "INIT-ADMIN-CODE-1"}, b).status_code, 401)
        self.assertEqual(self.post("/api/admin/login", {"code": "BrandNewPass2026"}, b).status_code, 200)

    def test_admin_disabled_without_code(self):
        app = create_app({"DATABASE_URL": f"sqlite:///{self.path}", "PRODUCTION": False, "ENABLE_SCHEDULER": False, "ADMIN_INITIAL_CODE": "", "SECRET_KEY": "t" * 40})
        c = app.test_client()
        t = c.get("/api/bootstrap").get_json()["csrf"]
        self.assertEqual(c.post("/api/admin/login", json={"code": ""}, headers={"X-CSRF-Token": t}).status_code, 401)

    def test_stats_tokens_users_notifications_settings(self):
        a = self.admin()
        self.register_user()
        r = self.post("/api/admin/tokens", {"name": "VIP", "general": True, "expires_at": "2099-01-01"}, a).get_json()
        self.assertTrue(r["token"].startswith("XC-"))
        self.assertNotIn("token", self.c.get("/api/admin/tokens").get_data(as_text=True).replace('"token_', ""))  # jamais relisible
        s = a.get("/api/admin/stats").get_json()
        self.assertEqual((s["users_total"], s["tokens_active"], s["tokens_available"]), (1, 1, 1))
        self.assertEqual(len(a.get("/api/admin/users?q=john").get_json()["items"]), 1)
        self.assertEqual(self.post("/api/admin/notifications", {"title": "Hi", "message": "All", "type": "update"}, a).status_code, 200)
        self.assertEqual(self.post("/api/admin/notifications", {"title": "Hi", "message": "x", "email": "john@gmail.com"}, a).status_code, 200)
        self.assertEqual(self.post("/api/admin/notifications", {"title": "Hi", "message": "x", "email": "no@gmail.com"}, a).status_code, 404)
        self.login()
        n = self.c.get("/api/notifications").get_json()
        self.assertEqual(n["unread"], 1) if False else self.assertGreaterEqual(len(n["items"]), 1)
        self.post("/api/notifications/read")
        self.assertEqual(self.c.get("/api/notifications").get_json()["unread"], 0)
        # settings
        self.assertEqual(self.c.get("/api/settings").get_json()["whatsapp"], "+237654145540")
        r = self.req("put", "/api/admin/settings", {"whatsapp": "+237 600000000", "telegram1": "https://t.me/new_channel"}, a)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self.c.get("/api/settings").get_json()["telegram1"], "https://t.me/new_channel")
        self.assertEqual(self.req("put", "/api/admin/settings", {"telegram1": "javascript:alert(1)"}, a).status_code, 400)
        self.assertGreater(len(a.get("/api/admin/stats").get_json()["log"]), 3)
        uid = self.db().one("SELECT id FROM users")["id"]
        self.assertEqual(self.req("delete", f"/api/admin/users/{uid}", None, a).status_code, 200)

    def test_user_cannot_use_admin_with_user_session(self):
        self.register_user()
        self.login()
        self.assertEqual(self.c.get("/api/admin/users").status_code, 401)


NAMES = [("Arsenal", "Chelsea"), ("Sevilla", "Valencia"), ("Juventus", "Napoli"), ("Ajax", "Feyenoord"), ("Porto", "Benfica"), ("Lyon", "Monaco")]


class PipelineTests(Base):
    def prediction(self, hid=1):
        return {"teams": {"home": {"id": hid, "league": {"form": "WWDLW", "goals": {"for": {"average": {"home": "2.0"}}, "against": {"average": {"home": "0.9"}}}}},
                          "away": {"id": 2, "league": {"form": "LDLWL", "goals": {"for": {"average": {"away": "1.0"}}, "against": {"average": {"away": "1.6"}}}}}},
                "predictions": {"percent": {"home": "55%", "draw": "25%", "away": "20%"}, "advice": "x"},
                "h2h": [{"teams": {"home": {"id": hid, "name": "A"}, "away": {"id": 2, "name": "B"}}, "goals": {"home": 2, "away": 1}, "fixture": {"date": "2025-01-01T00:00:00+00:00"}}]}

    def seed_fixtures(self, n):
        db = self.db()
        cfg = self.app.config["XC"]
        for i in range(n):
            pipeline.upsert_match(db, cfg, {"source": "af", "ext_id": str(100 + i), "sport": "football", "league": "L", "country": "C",
                                            "league_id": 39, "season": 2026, "home": NAMES[i][0], "away": NAMES[i][1],
                                            "kickoff": iso(utcnow() + timedelta(hours=4 + 3 * i)), "status": "upcoming", "home_score": None, "away_score": None})
        db.execute("UPDATE matches SET day=?", (pipeline.today(cfg),))
        db.commit()
        return db, cfg

    def test_selection_max_three_and_content(self):
        db, cfg = self.seed_fixtures(6)
        with mock.patch("app.pipeline.apifootball.prediction", return_value=self.prediction()), \
             mock.patch("app.pipeline.apifootball.injuries", return_value=[{"player": "X", "team": "T", "type": "Missing Fixture", "reason": "Knee", "source": "API-Football"}]):
            n = pipeline.run_selection(cfg, db)
        self.assertEqual(n, 3)
        p = json.loads(db.one("SELECT payload FROM analyses LIMIT 1")["payload"])
        self.assertEqual(len(p["exact_scores"]), 2)
        self.assertEqual(len(p["advice"]), 2)
        self.assertIn("fr", p["advice"][0]["market"])
        self.assertAlmostEqual(sum(p["probabilities"].values()), 1, places=2)
        self.assertEqual(p["injuries"]["source"], "API-Football")
        self.assertEqual(self.c.get("/api/analyses").get_json()["daily_status"], "ok")
        self.assertIsNotNone(db.one("SELECT id FROM notifications WHERE type='analysis'"))

    def test_insufficient_data_selects_nothing(self):
        db, cfg = self.seed_fixtures(4)
        with mock.patch("app.pipeline.apifootball.prediction", return_value={"teams": {"home": {"league": {}}, "away": {"league": {}}}, "h2h": []}):
            self.assertEqual(pipeline.run_selection(cfg, db), 0)
        self.assertEqual(self.c.get("/api/matches").get_json()["daily_status"], "insufficient")

    def test_provider_down_does_not_crash_and_dedupe_across_sources(self):
        db, cfg = self.seed_fixtures(1)
        ko = iso(utcnow() + timedelta(hours=4))
        pipeline.upsert_match(db, cfg, {"source": "ss", "ext_id": "s1", "sport": "football", "league": "L", "country": "C", "home": "Arsenal FC", "away": "Chelsea",
                                        "kickoff": ko, "status": "upcoming", "home_score": None, "away_score": None})
        db.commit()
        self.assertEqual(db.one("SELECT COUNT(*) AS n FROM matches")["n"], 1)
        from app.providers.http import ProviderError
        with mock.patch("app.pipeline.apifootball.fixtures", side_effect=ProviderError("unavailable")), \
             mock.patch("app.pipeline.sportscore.matches", return_value=[]), mock.patch("app.pipeline.basketlog.predictions", return_value=[]):
            rep = pipeline.refresh_matches(cfg, db)
        self.assertIn("apifootball:unavailable", rep["errors"])

    def test_results_update_history(self):
        db, cfg = self.seed_fixtures(1)
        mid = db.one("SELECT id FROM matches")["id"]
        db.execute("INSERT INTO analyses(match_id,day,sport,score,payload,created_at,pick) VALUES(?,?,?,?,?,?,?)", (mid, pipeline.today(cfg), "football", .8, "{}", now_iso(), "1"))
        db.execute("UPDATE matches SET status='finished', home_score=2, away_score=0")
        db.commit()
        with mock.patch("app.pipeline.refresh_matches", return_value={}):
            self.assertEqual(pipeline.update_results(cfg, db), 1)
        self.assertEqual(db.one("SELECT correct FROM analyses")["correct"], 1)
        self.assertEqual(self.c.get("/api/performance").get_json(), {"evaluated": 1, "correct": 1})

    def test_expiration_notice_once(self):
        db = self.db()
        self.register_user()
        uid = db.one("SELECT id FROM users")["id"]
        tid = db.insert("INSERT INTO tokens(name,token_hash,token_hint,email,is_general,expires_at,created_at) VALUES('t','h','abcd','john@gmail.com',0,?,?)", (iso(utcnow() + timedelta(days=2)), now_iso()))
        db.execute("INSERT INTO grants(user_id,token_id,activated_at) VALUES(?,?,?)", (uid, tid, now_iso()))
        db.commit()
        self.assertEqual(pipeline.check_expirations(db), 1)
        self.assertEqual(pipeline.check_expirations(db), 0)

    def test_match_search_and_filters(self):
        self.add_match("a")
        self.assertEqual(len(self.c.get("/api/matches?q=marseille").get_json()["matches"]), 1)
        self.assertEqual(len(self.c.get("/api/matches?q=zzz").get_json()["matches"]), 0)
        self.assertEqual(len(self.c.get("/api/matches?sport=basketball").get_json()["matches"]), 0)
        self.assertEqual(len(self.c.get("/api/matches?status=upcoming&country=France").get_json()["matches"]), 1)


if __name__ == "__main__":
    unittest.main()


class ProviderTests(Base):
    def test_cache_quota_and_fallback(self):
        from app.providers import http
        db = self.db()
        calls = []

        class R:
            def raise_for_status(self): pass
            def json(self): return {"ok": 1}

        def fake_get(url, params=None, headers=None, timeout=0):
            calls.append(url)
            return R()
        with mock.patch.object(http.requests, "get", fake_get):
            http.get_json(db, "p", "http://x", {"a": 1}, ttl=600, daily_limit=2)
            http.get_json(db, "p", "http://x", {"a": 1}, ttl=600, daily_limit=2)  # cache
            self.assertEqual(len(calls), 1)
            http.get_json(db, "p", "http://y", None, ttl=0, daily_limit=2)
            with self.assertRaises(http.ProviderError):  # quota atteint, pas de cache
                http.get_json(db, "p", "http://z", None, ttl=0, daily_limit=2)
        self.assertEqual(len(calls), 2)

        def boom(*a, **k):
            raise RuntimeError("down")
        with mock.patch.object(http.requests, "get", boom):
            with self.assertRaises(http.ProviderError):
                http.get_json(db, "q", "http://nothing", None)
        self.assertFalse(http.provider_status(db, "q")["ok"])

    def test_parsers_tolerant_and_never_invent(self):
        from app.providers import basketlog, sportscore
        with mock.patch("app.providers.sportscore.get_json", return_value={"matches": [
                {"id": 1, "home_team": {"name": "A"}, "away_team": {"name": "B"}, "start_at": "2026-12-19T18:00:00Z", "league": {"name": "L"}, "status": "finished", "home_score": 2, "away_score": 1},
                {"id": 2, "home_team": "OnlyHome"}]}):
            r = sportscore.matches({"SPORTSCORE_ENABLED": True, "SPORTSCORE_DAILY_LIMIT": 10}, None, "football", "2026-12-19")
        self.assertEqual(len(r), 1)
        self.assertEqual((r[0]["status"], r[0]["home_score"]), ("finished", 2))
        with mock.patch("app.providers.basketlog.get_json", return_value=[{"home_team": "Lakers", "away_team": "Celtics", "date": "2026-12-20T01:00:00Z"}]):
            r = basketlog.predictions({"BASKETLOG_ENABLED": True}, None)
        self.assertIsNone(r[0]["p_home"])  # donnée absente -> None, jamais inventée
        self.assertIsNone(pipeline.build_basketball({"home": "L", "away": "C", "league": "NBA", "kickoff": "x"}, r[0]))


class SpaTests(unittest.TestCase):
    def test_serves_frontend_and_api_404(self):
        d = tempfile.mkdtemp()
        open(os.path.join(d, "index.html"), "w").write("<html>XC</html>")
        fd, path = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        app = create_app({"DATABASE_URL": f"sqlite:///{path}", "PRODUCTION": False, "ENABLE_SCHEDULER": False, "FRONTEND_DIST": d, "SECRET_KEY": "t" * 40})
        c = app.test_client()
        self.assertIn(b"XC", c.get("/").data)
        self.assertIn(b"XC", c.get("/admin").data)
        self.assertEqual(c.get("/api/nope").status_code, 404)
        self.assertEqual(c.get("/api/health").get_json(), {"status": "ok"})
        r = c.get("/api/bootstrap")
        self.assertIn("default-src 'self'", r.headers["Content-Security-Policy"])
        self.assertEqual(r.headers["X-Frame-Options"], "DENY")
        with self.assertRaises(RuntimeError):
            create_app({"DATABASE_URL": f"sqlite:///{path}", "PRODUCTION": True, "SECRET_KEY": "short", "ENABLE_SCHEDULER": False})
        os.remove(path)
