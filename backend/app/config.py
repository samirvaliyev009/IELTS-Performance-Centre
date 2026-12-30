"""Runtime configuration. Everything lives inside the project folder."""
from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
APP_NAME = "IELTS Performance Centre"
VERSION = (ROOT / "VERSION").read_text(encoding="utf-8").strip()
HOST = "127.0.0.1"


def _load_env_file() -> None:
    env = ROOT / ".env"
    if not env.exists():
        return
    for raw in env.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip().strip('"'))


_load_env_file()

PORT = int(os.environ.get("IELTS_PORT", "9000"))
DATA_DIR = Path(os.environ.get("IELTS_DATA_DIR", ROOT / "data")).resolve()
RECORDINGS_DIR = DATA_DIR / "recordings"
BACKUP_DIR = DATA_DIR / "backups"
LOG_DIR = DATA_DIR / "logs"
RUN_DIR = DATA_DIR / "run"
DB_URL_FILE = DATA_DIR / "database.url"
SECRET_KEY_FILE = DATA_DIR / "secret.key"
FRONTEND_DIST = ROOT / "frontend" / "dist"
CONTENT_DIR = Path(__file__).resolve().parent / "content"
AUDIO_DIR = CONTENT_DIR / "audio"

for directory in (DATA_DIR, RECORDINGS_DIR, BACKUP_DIR, LOG_DIR, RUN_DIR):
    directory.mkdir(parents=True, exist_ok=True)


def database_url() -> str:
    """DATABASE_URL (environment or .env) wins; otherwise the URL written by scripts/manage.py."""
    url = os.environ.get("DATABASE_URL")
    if not url and DB_URL_FILE.exists():
        url = DB_URL_FILE.read_text(encoding="utf-8").strip()
    if not url:
        raise RuntimeError(
            "No database configured. Start the application with start.bat, or set DATABASE_URL in .env."
        )
    return url.replace("postgresql://", "postgresql+psycopg://", 1)
