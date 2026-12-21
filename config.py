import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")


class Config:
    IS_PRODUCTION = bool(
        os.environ.get("RENDER")
        or os.environ.get("QUEQEX_ENV", "").lower() == "production"
        or os.environ.get("FLASK_ENV", "").lower() == "production"
    )

    SECRET_KEY = os.environ.get("QUEQEX_SECRET_KEY", "queqe-x-dev-secret-key-change-in-prod")
    DB_ENGINE = os.environ.get("QUEQEX_DB_ENGINE", "sqlite")
    SQLITE_PATH = os.environ.get("QUEQEX_SQLITE_PATH", str(BASE_DIR / "queqe_x.db"))
    DATABASE_URI = os.environ.get("QUEQEX_DATABASE_URI", f"sqlite:///{SQLITE_PATH}")
    UPLOAD_FOLDER = str(BASE_DIR / "static" / "uploads" / "food")
    MAX_CONTENT_LENGTH = 5 * 1024 * 1024
    ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "webp", "gif", "svg"}

    # Production Session & Cookie Security
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = IS_PRODUCTION
    PREFERRED_URL_SCHEME = "https" if IS_PRODUCTION else "http"

    # SMTP Configuration (loaded via python-dotenv / environment variables)
    SMTP_HOST = os.environ.get("SMTP_HOST", "").strip()
    SMTP_PORT = int(os.environ.get("SMTP_PORT", "587") or 587)
    SMTP_USERNAME = os.environ.get("SMTP_USERNAME", "").strip()
    SMTP_PASSWORD = os.environ.get("SMTP_PASSWORD", "").strip()
    SENDER_EMAIL = os.environ.get("SENDER_EMAIL", "").strip()
