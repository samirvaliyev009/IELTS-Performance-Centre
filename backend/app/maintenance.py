"""Migration, start-up recovery and in-app restore."""
from __future__ import annotations

import logging
import threading
from datetime import timedelta
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import select

from . import seed
from .config import RECORDINGS_DIR, ROOT, database_url
from .database import engine, session_scope
from .models import SpeakingRecording, TestAttempt, utcnow
from .services import attempts, backup

log = logging.getLogger("ielts.maintenance")
busy = threading.Event()  # set while a restore replaces the database; the API answers 503 meanwhile
_lock = threading.Lock()


def migrate() -> None:
    config = Config()
    config.set_main_option("script_location", str(ROOT / "backend" / "alembic"))
    config.set_main_option("sqlalchemy.url", database_url().replace("%", "%%"))
    command.upgrade(config, "head")


def recover() -> None:
    """Repairs what an unexpected shutdown may have left behind."""
    with session_scope() as db:
        for row in db.scalars(select(SpeakingRecording).where(SpeakingRecording.status == "partial")):
            path = RECORDINGS_DIR / row.file_name
            size = path.stat().st_size if path.exists() else 0
            if size == 0:
                if row.created_at > utcnow() - timedelta(days=1):
                    continue  # a browser may still be recording into it while the server restarts
                db.delete(row)
                path.unlink(missing_ok=True)
            elif row.size_bytes != size:
                row.size_bytes = size
        for attempt in db.scalars(select(TestAttempt).where(TestAttempt.status == "in_progress", TestAttempt.deadline < utcnow(), TestAttempt.mock_id.is_(None))):
            attempts.expire(db, attempt)


def prepare() -> None:
    migrate()
    with session_scope() as db:
        seed.run(db)
    recover()


def restore(path: Path) -> str:
    """Returns the name of the safety backup. On failure the previous data stays in place."""
    if not _lock.acquire(blocking=False):
        raise backup.BackupError("A restore is already running.")
    busy.set()
    try:
        safety = backup.create("before-restore")
        engine.dispose()
        backup.restore(path)
        engine.dispose()
        prepare()
        log.info("restored %s", path.name)
        return safety.name
    finally:
        engine.dispose()
        busy.clear()
        _lock.release()
