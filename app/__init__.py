"""Complaints Management System (CMS): Flask application factory."""
from pathlib import Path

from flask import Flask, render_template
from sqlalchemy import event
from sqlalchemy.engine import Engine

from .config import BASE_DIR, Config
from .domain import clock
from .extensions import csrf, db, login_manager

SCHEMA = BASE_DIR / "docs" / "design" / "schema.sql"


@event.listens_for(Engine, "connect")
def _sqlite_fk(dbapi_conn, _):
    """SQLite enforces foreign keys only when asked, per connection."""
    if type(dbapi_conn).__module__.startswith("sqlite3"):
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA foreign_keys = ON")
        cur.close()


def init_db() -> None:
    """Create the database from the reviewed DDL (CHECKs, triggers and views included)."""
    engine = db.engine
    if engine.dialect.name == "sqlite":
        raw = engine.raw_connection()
        try:
            raw.driver_connection.executescript(SCHEMA.read_text(encoding="utf-8"))
            raw.commit()
        finally:
            raw.close()
    else:                                  # PostgreSQL: models + Alembic (06-database.md §7)
        db.create_all()


def create_app(config: type = Config) -> Flask:
    app = Flask(__name__, instance_path=str(BASE_DIR / "instance"))
    app.config.from_object(config)
    Path(app.instance_path).mkdir(exist_ok=True)
    Path(app.config["UPLOAD_DIR"]).mkdir(parents=True, exist_ok=True)
    clock.pin(app.config.get("CMS_TODAY") or None)

    db.init_app(app)
    csrf.init_app(app)
    login_manager.init_app(app)
    login_manager.login_view = "auth.login"
    login_manager.login_message = "سجّل الدخول للمتابعة"

    from . import models  # noqa: F401  (register mappers)
    from .models import User

    @login_manager.user_loader
    def load_user(uid):
        user = db.session.get(User, int(uid))
        return user if user and user.is_active else None

    from .web import filters
    filters.register(app)

    from .blueprints import register_blueprints
    register_blueprints(app)

    @app.after_request
    def security_headers(resp):          # defence in depth (NFR): no framing, no sniffing, local scripts only
        resp.headers.setdefault("X-Frame-Options", "DENY")
        resp.headers.setdefault("X-Content-Type-Options", "nosniff")
        resp.headers.setdefault("Referrer-Policy", "same-origin")
        resp.headers.setdefault("Content-Security-Policy",
                                "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; "
                                "script-src 'self' 'unsafe-inline'; frame-ancestors 'none'; form-action 'self'")
        return resp

    from . import cli
    cli.register(app)

    @app.errorhandler(403)
    def forbidden(_):
        return render_template("errors/403.html"), 403

    @app.errorhandler(404)
    def not_found(_):
        return render_template("errors/404.html"), 404

    @app.errorhandler(409)
    def conflict(e):
        return render_template("errors/409.html", message=getattr(e, "description", "")), 409

    return app
