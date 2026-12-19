import logging
import os
import threading
import time

from flask import Flask, abort, g, jsonify, request, send_from_directory, session
from werkzeug.middleware.proxy_fix import ProxyFix

from . import config as config_mod
from . import pipeline, security
from .config import DEFAULT_SETTINGS
from .db import DB, init_schema

log = logging.getLogger("xpert")


def create_app(overrides=None):
    cfg = config_mod.load(overrides)
    if cfg["PRODUCTION"] and len(cfg["SECRET_KEY"]) < 32:
        raise RuntimeError("SECRET_KEY (32+ caractères) obligatoire en production")
    if not cfg["SECRET_KEY"]:
        cfg["SECRET_KEY"] = "dev-only-" + "x" * 32
    dist = cfg["FRONTEND_DIST"] or os.path.join(os.path.dirname(__file__), "..", "..", "frontend", "dist")
    app = Flask(__name__, static_folder=None)
    app.config["XC"] = cfg
    app.config.update(SECRET_KEY=cfg["SECRET_KEY"], SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax",
                      SESSION_COOKIE_SECURE=cfg["PRODUCTION"], PERMANENT_SESSION_LIFETIME=7 * 24 * 3600,
                      MAX_CONTENT_LENGTH=64 * 1024, JSON_SORT_KEYS=False)
    if cfg["TRUSTED_PROXIES"]:
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=cfg["TRUSTED_PROXIES"], x_proto=cfg["TRUSTED_PROXIES"])

    init = DB(cfg["DATABASE_URL"])
    init_schema(init)
    init.close()

    from .routes_admin import bp as admin_bp
    from .routes_public import bp as public_bp
    from .routes_user import bp as user_bp
    for bp in (public_bp, user_bp):
        app.register_blueprint(bp, url_prefix="/api")
    app.register_blueprint(admin_bp, url_prefix="/api/admin")

    @app.before_request
    def _open():
        g.db = DB(cfg["DATABASE_URL"])
        if "csrf" not in session:
            session["csrf"] = security.make_token()
        if request.path.startswith("/api/") and request.method in ("POST", "PUT", "PATCH", "DELETE"):
            sent = request.headers.get("X-CSRF-Token", "")
            if not sent or not security.const_eq(sent, session["csrf"]):
                return jsonify({"error": "csrf"}), 403

    @app.teardown_request
    def _close(exc):
        db = g.pop("db", None)
        if db:
            if exc:
                db.rollback()
            db.close()

    @app.after_request
    def _headers(resp):
        resp.headers["X-Content-Type-Options"] = "nosniff"
        resp.headers["X-Frame-Options"] = "DENY"
        resp.headers["Referrer-Policy"] = "same-origin"
        resp.headers["Content-Security-Policy"] = ("default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; "
                                                   "script-src 'self'; connect-src 'self'; frame-ancestors 'none'")
        if request.path.startswith("/api/"):
            resp.headers["Cache-Control"] = "no-store"
        return resp

    @app.errorhandler(404)
    def _nf(e):
        if request.path.startswith("/api/"):
            return jsonify({"error": "not_found"}), 404
        return _spa("")

    @app.errorhandler(500)
    def _500(e):
        return jsonify({"error": "server_error"}), 500

    @app.route("/", defaults={"path": ""})
    @app.route("/<path:path>")
    def _spa(path):
        if path.startswith("api/"):
            abort(404)
        full = os.path.join(dist, path)
        if path and os.path.isfile(full):
            return send_from_directory(dist, path)
        if os.path.isfile(os.path.join(dist, "index.html")):
            return send_from_directory(dist, "index.html")
        return jsonify({"error": "frontend_not_built"}), 503

    if cfg["ENABLE_SCHEDULER"]:
        start_scheduler(cfg)
    return app


def start_scheduler(cfg, interval=900):
    """Thread planificateur (1 seul processus gunicorn recommandé). Chaque tick utilise des appels mis en cache."""
    def loop():
        time.sleep(15)
        while True:
            db = None
            try:
                db = DB(cfg["DATABASE_URL"])
                out = pipeline.tick(cfg, db)
                log.info("tick %s", out)
            except Exception:  # noqa
                log.exception("scheduler tick failed")
            finally:
                if db:
                    db.close()
            time.sleep(interval)
    threading.Thread(target=loop, daemon=True, name="xpert-scheduler").start()
