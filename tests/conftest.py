"""Shared fixtures for the Flask system (tests/unit, tests/integration).

The demo seed runs the real transitions (~6 s), so it runs once per session into a SQLite file;
every test then gets its own copy of that file, so tests never see each other's changes.
"""
import shutil

import pytest


@pytest.fixture(scope="session")
def seeded_db(tmp_path_factory):
    from app import create_app, init_db
    from app.config import TestConfig
    from app.seed import seed

    path = tmp_path_factory.mktemp("seed") / "seed.db"

    class SeedConfig(TestConfig):
        SQLALCHEMY_DATABASE_URI = f"sqlite:///{path}"
        UPLOAD_DIR = str(path.parent / "uploads")

    app = create_app(SeedConfig)
    with app.app_context():
        init_db()
        seed()
        from app.extensions import db
        db.session.remove()
        db.engine.dispose()
    return path


def _isolated_client_class():
    from flask import g
    from flask.testing import FlaskClient

    class Client(FlaskClient):
        """The test keeps one app context open (for DB asserts), so requests share `g`.
        Flask-Login caches the user in g; drop it so each client is its own session."""
        def open(self, *a, **kw):
            g.pop("_login_user", None)
            return super().open(*a, **kw)
    return Client


@pytest.fixture
def app(seeded_db, tmp_path):
    from app import create_app
    from app.config import TestConfig

    db_file = tmp_path / "cms.db"
    shutil.copy(seeded_db, db_file)
    uploads = tmp_path / "uploads"
    if (seeded_db.parent / "uploads").exists():
        shutil.copytree(seeded_db.parent / "uploads", uploads)

    class Cfg(TestConfig):
        SQLALCHEMY_DATABASE_URI = f"sqlite:///{db_file}"
        UPLOAD_DIR = str(uploads)

    app = create_app(Cfg)
    app.test_client_class = _isolated_client_class()
    with app.app_context():
        yield app
        from app.extensions import db
        db.session.remove()
        db.engine.dispose()


@pytest.fixture
def client(app):
    return app.test_client()


@pytest.fixture
def login(app):
    """login(user_or_name, role=None) -> a fresh test client signed in (demo login, as the UI's quick login)."""
    from app.models import User

    def _login(who, role=None):
        u = who if isinstance(who, User) else User.query.filter_by(full_name=who).one()
        cl = app.test_client()
        r = cl.post("/demo", data={"user_id": u.id})
        assert r.status_code in (302, 303), r.status_code
        if role:
            cl.post("/role", data={"role": role})
        return cl
    return _login


@pytest.fixture
def user_with(app):
    """user_with(role, **filters) -> first active user holding that role."""
    from app.models import User, UserRole

    def _get(role, **kw):
        q = User.query.join(UserRole).filter(UserRole.role == role, User.is_active.is_(True))
        for k, v in kw.items():
            q = q.filter(getattr(User, k) == v)
        return q.order_by(User.id).first()
    return _get
