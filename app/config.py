"""Application configuration loaded from environment variables."""

import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


class Config:
    SECRET_KEY = os.getenv("SECRET_KEY", "dev-exam-seating-secret-change-in-prod")
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"

    DB_BACKEND = os.getenv("DB_BACKEND", "auto").lower()

    # MySQL configuration (primary production backend)
    MYSQL_HOST = os.getenv("MYSQL_HOST", "127.0.0.1")
    MYSQL_PORT = int(os.getenv("MYSQL_PORT", "3306"))
    MYSQL_USER = os.getenv("MYSQL_USER", "root")
    MYSQL_PASSWORD = os.getenv("MYSQL_PASSWORD", "")
    MYSQL_DATABASE = os.getenv("MYSQL_DATABASE", "exam_seating_db")

    # SQLite fallback configuration (zero-setup local demo & testing)
    SQLITE_PATH = os.getenv(
        "SQLITE_PATH",
        str(BASE_DIR / "instance" / "exam_seating.db"),
    )

    AUTO_SEED = os.getenv("AUTO_SEED", "true").lower() in ("1", "true", "yes")
    MAX_CONTENT_LENGTH = 8 * 1024 * 1024  # 8 MB CSV upload limit
