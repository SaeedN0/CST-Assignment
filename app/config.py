"""Configuration. Switching to PostgreSQL is a DATABASE_URL change (06-database.md §7)."""
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent


class Config:
    SECRET_KEY = os.environ.get("SECRET_KEY", "dev-only-change-me")
    SQLALCHEMY_DATABASE_URI = os.environ.get("DATABASE_URL", f"sqlite:///{BASE_DIR / 'instance' / 'cms.db'}")
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    UPLOAD_DIR = Path(os.environ.get("UPLOAD_DIR", BASE_DIR / "uploads"))
    MAX_CONTENT_LENGTH = 6 * 1024 * 1024          # request cap; per-file limit (5MB, A-12) checked in services
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = os.environ.get("CMS_HTTPS", "0") == "1"     # on behind HTTPS in production
    # "Today" can be pinned for demos and tests (e.g. CMS_TODAY=2026-10-14); empty = real clock.
    CMS_TODAY = os.environ.get("CMS_TODAY", "")
    DEMO_MODE = os.environ.get("CMS_DEMO", "1") == "1"   # shows the quick-login list and mock OTP codes
    PROVIDER_TIMEOUT_SECONDS = 5                   # NFR-17


class TestConfig(Config):
    TESTING = True
    SQLALCHEMY_DATABASE_URI = "sqlite://"
    WTF_CSRF_ENABLED = False
    CMS_TODAY = "2026-10-14"
    SERVER_NAME = "cms.test"
