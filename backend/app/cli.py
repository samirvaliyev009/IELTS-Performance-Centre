"""Commands that scripts/manage.py runs inside the application's own Python environment."""
from __future__ import annotations

import getpass
import sys
from pathlib import Path

from . import maintenance
from .config import DATA_DIR, VERSION
from .services import backup

VERSION_FILE = DATA_DIR / "version.txt"


def _has_data() -> bool:
    from sqlalchemy import inspect

    from .database import engine
    return inspect(engine).has_table("users")


def before_start() -> None:
    """Protects existing data: a backup before a new version changes the database, otherwise one a day."""
    if not _has_data():
        return
    known = VERSION_FILE.read_text(encoding="utf-8").strip() if VERSION_FILE.exists() else ""
    created = backup.create("before-update") if known and known != VERSION else backup.automatic()
    if created:
        print(f"Automatic backup: {created.name}")


def started() -> None:
    VERSION_FILE.write_text(VERSION, encoding="utf-8")


def create_backup() -> None:
    path = backup.create("manual")
    print(f"Backup created: {path} ({path.stat().st_size / 1e6:.1f} MB)")


def list_backups() -> None:
    for item in backup.listing():
        print(f"{item['name']}|{item['size_bytes'] / 1e6:.1f} MB, {item['recordings']} recordings, {item['label']}")


def restore(source: str) -> None:
    path = Path(source)
    if not path.is_file():
        path = backup.resolve(source)
    manifest = backup.read_manifest(path)
    safety = maintenance.restore(path)
    print(f"Restored the backup of {manifest['created_at'][:16].replace('T', ' ')} (version {manifest['version']}).")
    print(f"The data you had before is kept in: {safety}")


def reset_password() -> None:
    from sqlalchemy import func, select

    from .database import session_scope
    from .models import AuthSession, User
    from .security import hash_password
    with session_scope() as db:
        names = list(db.scalars(select(User.username).order_by(User.username)))
        if not names:
            raise SystemExit("There are no accounts yet.")
        print("Accounts: " + ", ".join(names))
        name = input("Username: ").strip()
        user = db.scalar(select(User).where(func.lower(User.username) == name.lower()))
        if user is None:
            raise SystemExit("This account does not exist.")
        first = getpass.getpass("New password (at least 8 characters, not shown): ")
        if not 8 <= len(first) <= 200:
            raise SystemExit("The password must have at least 8 characters.")
        if first != getpass.getpass("Repeat the new password: "):
            raise SystemExit("The passwords do not match.")
        user.password_hash = hash_password(first)
        for session in db.scalars(select(AuthSession).where(AuthSession.user_id == user.id)):
            db.delete(session)
    print("The password was changed. Please sign in again.")


COMMANDS = {"before-start": before_start, "started": started, "backup": create_backup, "list-backups": list_backups, "restore": restore, "reset-password": reset_password}

if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[union-attr]
    try:
        COMMANDS[sys.argv[1]](*sys.argv[2:])
    except backup.BackupError as exc:
        raise SystemExit(f"ERROR: {exc}") from None
