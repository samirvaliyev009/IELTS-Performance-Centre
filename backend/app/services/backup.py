"""Backup archives: database dump + recordings + a manifest. Shared by the app and the .bat launchers."""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from datetime import datetime
from pathlib import Path
from urllib.parse import unquote, urlparse

from ..config import APP_NAME, BACKUP_DIR, RECORDINGS_DIR, ROOT, VERSION, database_url

NAME = re.compile(r"^ielts-backup-[\w.-]+\.zip$")
RECORDING = re.compile(r"^recordings/[\w.-]+$")
KEEP_AUTOMATIC = 14


class BackupError(Exception):
    pass


def pg_bin(tool: str) -> str:
    """Finds a PostgreSQL client tool: PG_BIN, the bundled runtime, a Windows installation, then PATH."""
    name = tool + (".exe" if sys.platform == "win32" else "")
    folders = [Path(p) for p in (os.environ.get("PG_BIN"), ROOT / "runtime" / "pgsql" / "bin") if p]
    if sys.platform == "win32":
        base = Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "PostgreSQL"
        folders += sorted(base.glob("*/bin"), key=lambda p: [int(x) for x in re.findall(r"\d+", p.parent.name)] or [0], reverse=True)
    else:
        folders += sorted(Path("/usr/lib/postgresql").glob("*/bin"), reverse=True)
    for folder in folders:
        if (folder / name).exists():
            return str(folder / name)
    found = shutil.which(tool)
    if found:
        return found
    raise BackupError(f"The PostgreSQL tool “{tool}” was not found.")


def _connection() -> tuple[list[str], dict[str, str], str]:
    url = urlparse(database_url().replace("postgresql+psycopg://", "postgresql://", 1))
    env = {**os.environ, "PGPASSWORD": unquote(url.password or "")}
    return ["-h", url.hostname or "127.0.0.1", "-p", str(url.port or 5432), "-U", unquote(url.username or "postgres")], env, url.path.lstrip("/")


def _run(command: list[str], env: dict[str, str]) -> None:
    flags = {"creationflags": subprocess.CREATE_NO_WINDOW} if sys.platform == "win32" else {}  # type: ignore[attr-defined]
    result = subprocess.run(command, env=env, capture_output=True, text=True, errors="replace", **flags)
    if result.returncode != 0:
        raise BackupError((result.stderr or "The database tool failed.").strip()[-600:])


def create(label: str = "manual") -> Path:
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    target = BACKUP_DIR / f"ielts-backup-{VERSION}-{stamp}-{label}.zip"
    counter = 1
    while target.exists():
        counter += 1
        target = BACKUP_DIR / f"ielts-backup-{VERSION}-{stamp}-{label}-{counter}.zip"
    connection, env, database = _connection()
    with tempfile.TemporaryDirectory(dir=BACKUP_DIR) as folder:
        dump = Path(folder) / "database.dump"
        _run([pg_bin("pg_dump"), *connection, "--format=custom", "--no-owner", "--no-privileges", "--file", str(dump), database], env)
        recordings = [p for p in RECORDINGS_DIR.iterdir() if p.is_file()]
        partial = Path(folder) / "archive.zip"
        with zipfile.ZipFile(partial, "w", zipfile.ZIP_DEFLATED) as archive:
            archive.write(dump, "database.dump")
            for recording in recordings:
                archive.write(recording, f"recordings/{recording.name}", zipfile.ZIP_STORED)
            archive.writestr("manifest.json", json.dumps({"application": APP_NAME, "version": VERSION, "created_at": datetime.now().astimezone().isoformat(), "label": label, "recordings": len(recordings)}))
        os.replace(partial, target)  # a half-written archive never gets the final name
    return target


def listing() -> list[dict]:
    items = []
    for path in sorted(BACKUP_DIR.glob("ielts-backup-*.zip"), key=lambda p: p.stat().st_mtime, reverse=True):
        try:
            manifest = read_manifest(path)
        except BackupError:
            continue
        items.append({"name": path.name, "size_bytes": path.stat().st_size, "created_at": manifest["created_at"], "version": manifest["version"], "label": manifest.get("label", ""), "recordings": manifest.get("recordings", 0)})
    return items


def resolve(name: str) -> Path:
    path = BACKUP_DIR / name
    if not NAME.match(name) or not path.is_file():
        raise BackupError("This backup file does not exist.")
    return path


def read_manifest(path: Path) -> dict:
    try:
        with zipfile.ZipFile(path) as archive:
            names = set(archive.namelist())
            manifest = json.loads(archive.read("manifest.json"))
    except (OSError, zipfile.BadZipFile, KeyError, ValueError) as exc:
        raise BackupError("This file is not a readable backup of this application.") from exc
    if "database.dump" not in names or manifest.get("application") != APP_NAME:
        raise BackupError("This file is not a backup of this application.")
    return manifest


def _version(text: str) -> tuple[int, ...]:
    return tuple(int(x) for x in re.findall(r"\d+", text))


def restore(path: Path) -> dict:
    """Replaces the database and adds the recordings. The caller stops all other database use first."""
    manifest = read_manifest(path)
    if _version(manifest["version"]) > _version(VERSION):
        raise BackupError(f"This backup was made with the newer version {manifest['version']}. Update the application first.")
    connection, env, database = _connection()
    with tempfile.TemporaryDirectory(dir=BACKUP_DIR) as folder, zipfile.ZipFile(path) as archive:
        if archive.testzip() is not None:
            raise BackupError("The backup file is damaged.")
        dump = Path(archive.extract("database.dump", folder))
        _run([pg_bin("pg_restore"), "--list", str(dump)], env)  # readable before anything is changed
        # schema reset and restore happen in one transaction: a failure leaves the current data untouched
        script = Path(folder) / "restore.sql"
        _run([pg_bin("pg_restore"), "--no-owner", "--no-privileges", "--file", str(script), str(dump)], env)
        body = script.read_text(encoding="utf-8")
        body = re.sub(r"^CREATE SCHEMA public;$", "", body, flags=re.M)
        body = re.sub(r"^COMMENT ON SCHEMA public .*;$", "", body, flags=re.M)
        script.write_text("DROP SCHEMA public CASCADE;\nCREATE SCHEMA public;\n" + body, encoding="utf-8")
        _run([pg_bin("psql"), *connection, "--dbname", database, "--no-psqlrc", "--quiet", "--single-transaction", "--set", "ON_ERROR_STOP=1", "--file", str(script)], env)
        for name in archive.namelist():
            if RECORDING.match(name):
                with archive.open(name) as source, (RECORDINGS_DIR / name.split("/", 1)[1]).open("wb") as out:
                    shutil.copyfileobj(source, out)
    return manifest


def automatic() -> Path | None:
    """One automatic backup per day; the newest fourteen are kept. Manual backups are never removed."""
    stamp = datetime.now().strftime("%Y%m%d")
    existing = sorted(BACKUP_DIR.glob("ielts-backup-*-auto.zip"), key=lambda p: p.stat().st_mtime)
    if any(f"-{stamp}-" in p.name for p in existing):
        return None
    created = create("auto")
    for old in existing[: max(0, len(existing) + 1 - KEEP_AUTOMATIC)]:
        old.unlink(missing_ok=True)
    return created
