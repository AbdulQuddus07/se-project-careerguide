import os
from datetime import timedelta
from pathlib import Path

from dotenv import load_dotenv


BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


class Config:
    SECRET_KEY = os.getenv("SECRET_KEY")
    SQLALCHEMY_DATABASE_URI = os.getenv(
        "DATABASE_URL",
        f"sqlite:///{BASE_DIR / 'instance' / 'careerguide.db'}",
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = (
        os.getenv("SESSION_COOKIE_SECURE", "false").lower() == "true"
    )
    ENABLE_LLM = os.getenv("ENABLE_LLM", "false").lower() == "true"
    UPLOAD_FOLDER = os.environ.get("UPLOAD_FOLDER") or (
        "/tmp/uploads" if os.environ.get("VERCEL") else str(BASE_DIR / "uploads")
    )
    LOG_FOLDER = os.environ.get("LOG_FOLDER") or (
        "/tmp/logs" if os.environ.get("VERCEL") else str(BASE_DIR / "logs")
    )
    MAX_CONTENT_LENGTH = 5 * 1024 * 1024
    PERMANENT_SESSION_LIFETIME = timedelta(hours=2)
    RATELIMIT_ENABLED = True
    # Development mode: show the password-reset link on screen (no email server needed).
    DEV_SHOW_RESET_LINK = os.getenv("DEV_SHOW_RESET_LINK", "true").lower() == "true"
    RESET_TOKEN_MINUTES = 60


class TestingConfig(Config):
    SECRET_KEY = "test-only-careerguide-secret"
    TESTING = True
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
    WTF_CSRF_ENABLED = False
    SESSION_COOKIE_SECURE = False
    RATELIMIT_ENABLED = False
