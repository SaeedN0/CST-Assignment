"""Flask CLI: init-db, seed, sla tick, outbox run.

    flask --app app init-db        create the database from docs/design/schema.sql
    flask --app app seed           demo data (runs the real transitions with a back-dated clock)
    flask --app app sla tick       one timer pass (warnings, timeouts, escalations)
    flask --app app outbox run     deliver pending domain events
"""
import click
from flask import current_app
from flask.cli import AppGroup

from . import init_db
from .extensions import db


def register(app):
    @app.cli.command("init-db")
    @click.option("--force", is_flag=True, help="delete the existing SQLite file first")
    def init_db_cmd(force):
        uri = current_app.config["SQLALCHEMY_DATABASE_URI"]
        if force and uri.startswith("sqlite:///"):
            from pathlib import Path
            db.session.remove()
            db.engine.dispose()
            Path(uri.replace("sqlite:///", "")).unlink(missing_ok=True)
        init_db()
        click.echo("database created from docs/design/schema.sql")

    @app.cli.command("seed")
    def seed_cmd():
        from .seed import seed
        summary = seed()
        for k, v in summary.items():
            click.echo(f"{k}: {v}")

    sla_group = AppGroup("sla", help="SLA timer")

    @sla_group.command("tick")
    def tick_cmd():
        from .services.timer import tick
        click.echo(tick())

    app.cli.add_command(sla_group)

    outbox_group = AppGroup("outbox", help="domain events")

    @outbox_group.command("run")
    def outbox_cmd():
        from .services.outbox import drain
        click.echo(f"processed {drain()} deliveries")

    app.cli.add_command(outbox_group)
