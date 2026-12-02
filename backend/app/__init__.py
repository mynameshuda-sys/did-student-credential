"""Flask app factory for the student-credential prototype.

Run (from the repo root):  flask --app backend.app run --host 127.0.0.1 --port 5000
"""
from __future__ import annotations

import logging

from eth_account import Account
from flask import Flask, jsonify, render_template, request
from werkzeug.exceptions import HTTPException

from . import db
from .chain import Chain, ChainUnavailable
from .common import MAX_JSON_BYTES, json_error
from .config import load_config

LOG_FORMAT = "%(asctime)s %(levelname)s %(name)s: %(message)s"
_log_files: set[str] = set()


def _attach_log_file(path: str | None) -> None:
    """Also write all log records (app + request lines) to a file, once per path."""
    if not path or path in _log_files:
        return
    from pathlib import Path

    Path(path).parent.mkdir(parents=True, exist_ok=True)
    handler = logging.FileHandler(path, encoding="utf-8")
    handler.setFormatter(logging.Formatter(LOG_FORMAT))
    logging.getLogger().addHandler(handler)
    _log_files.add(path)


CSP = (
    "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
    "connect-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'"
)


def create_app(test_config: dict | None = None) -> Flask:
    app = Flask(__name__)
    cfg = load_config(test_config)
    app.config.update(cfg)
    app.config["SECRET_KEY"] = cfg["FLASK_SECRET_KEY"]
    # Leave headroom above the 64 KB JSON limit so oversized JSON gets a clean MALFORMED answer.
    app.config["MAX_CONTENT_LENGTH"] = MAX_JSON_BYTES * 4
    app.config["JSON_SORT_KEYS"] = False

    # Public addresses only; the private keys stay in config and are never sent anywhere.
    app.config["ADMIN_ADDRESS"] = Account.from_key(cfg["ADMIN_PRIVATE_KEY"]).address
    app.config["ISSUER_ADDRESS"] = Account.from_key(cfg["ISSUER_PRIVATE_KEY"]).address

    logging.basicConfig(level=logging.INFO, format=LOG_FORMAT)
    app.logger.setLevel(logging.INFO)
    _attach_log_file(cfg.get("LOG_FILE"))

    if cfg.get("PUBLIC_DEMO"):
        # Hosted behind one HTTPS proxy: trust its X-Forwarded-For / -Proto (for rate limits).
        from werkzeug.middleware.proxy_fix import ProxyFix

        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1)

    db.init_db(cfg["DATABASE_PATH"])
    app.teardown_appcontext(db.close_db)

    app.extensions["chain"] = Chain(
        cfg["RPC_URL"], cfg["CHAIN_ID"], cfg["DEPLOYMENT_FILE"], cfg["ABI_FILE"], cfg["CHAIN_TIMEOUT_SECONDS"]
    )

    from .activity import bp as activity_bp
    from .admin import bp as admin_bp
    from .issuer import bp as issuer_bp
    from .verifier import bp as verifier_bp
    from .wallet import bp as wallet_bp

    for bp in (admin_bp, issuer_bp, wallet_bp, verifier_bp, activity_bp):
        app.register_blueprint(bp)

    @app.after_request
    def security_headers(resp):
        resp.headers["Content-Security-Policy"] = CSP
        resp.headers["X-Content-Type-Options"] = "nosniff"
        resp.headers["X-Frame-Options"] = "DENY"
        resp.headers["Referrer-Policy"] = "no-referrer"
        if request.path.startswith("/api/"):
            resp.headers["Cache-Control"] = "no-store"
        return resp

    @app.errorhandler(HTTPException)
    def http_error(exc: HTTPException):
        if request.path.startswith("/api/"):
            if exc.code == 413:
                return json_error("MALFORMED", "The submission is too large.", 413)
            return json_error(exc.name.upper().replace(" ", "_"), exc.description or exc.name, exc.code or 500)
        return exc

    @app.errorhandler(Exception)
    def unexpected_error(exc: Exception):
        # Generic answer, no stack trace in the response. Log only the exception type.
        app.logger.error("unhandled error on %s: %s", request.path, type(exc).__name__)
        if request.path.startswith("/api/"):
            return json_error("INTERNAL_ERROR", "Something went wrong.", 500)
        return "Internal error", 500

    @app.get("/api/health")
    def health():
        try:
            info = app.extensions["chain"].health()
        except ChainUnavailable:
            return json_error("CHAIN_UNAVAILABLE", "The blockchain could not be reached.", 503)
        info.update({
            "ok": True,
            "admin_address": app.config["ADMIN_ADDRESS"],
            "issuer_address": app.config["ISSUER_ADDRESS"],
            "issuer_name": app.config["ISSUER_NAME"],
            "public_demo": bool(app.config.get("PUBLIC_DEMO")),
        })
        return jsonify(info)

    @app.get("/")
    def index():
        return render_template("index.html")

    @app.get("/admin")
    def admin_page():
        return render_template("admin.html")

    @app.get("/issuer")
    def issuer_page():
        return render_template("issuer.html")

    @app.get("/wallet")
    def wallet_page():
        return render_template("wallet.html")

    @app.get("/verifier")
    def verifier_page():
        return render_template("verifier.html")

    @app.get("/activity")
    def activity_page():
        return render_template("activity.html")

    return app
