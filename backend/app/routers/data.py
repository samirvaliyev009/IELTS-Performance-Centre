"""Backups, recycle bin and data export."""
from __future__ import annotations

import json
from datetime import date, datetime, time
from typing import Literal

from fastapi import APIRouter, File, HTTPException, Request, Response, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy import inspect, select

from .. import maintenance
from ..config import BACKUP_DIR, RECORDINGS_DIR, VERSION
from ..deps import DB, Body, CurrentUser, owned, pick
from ..models import (AIAssessment, GrammarAnswer, GrammarError, ListeningAnswer, MockExamination, PerformanceHistory, ReadingAnswer, SavedPassage, SpeakingAnswer, SpeakingAssessment, SpeakingRecording, StudyPlan, StudySession,
                      StudyTask, TestAttempt, UserSettings, Vocabulary, VocabularyReview, WritingAnswer, WritingAssessment)
from ..services import assessments, backup, performance

router = APIRouter(prefix="/api/data", tags=["data"])


# ---------------------------------------------------------------- backups
@router.get("/backups")
def backups(user: CurrentUser) -> dict:
    return {"items": backup.listing(), "folder": str(BACKUP_DIR), "keep_automatic": backup.KEEP_AUTOMATIC}


@router.post("/backups", status_code=201)
def create_backup(user: CurrentUser) -> dict:
    path = backup.create("manual")
    return next(b for b in backup.listing() if b["name"] == path.name)


@router.get("/backups/{name}")
def download_backup(name: str, user: CurrentUser) -> FileResponse:
    return FileResponse(backup.resolve(name), media_type="application/zip", filename=name)


@router.post("/backups/upload", status_code=201)
def upload_backup(user: CurrentUser, file: UploadFile = File()) -> dict:
    """Adds a backup file, for example from another computer, to the list. Nothing is restored yet."""
    name = f"ielts-backup-imported-{datetime.now():%Y%m%d-%H%M%S}.zip"
    target, temporary = BACKUP_DIR / name, BACKUP_DIR / f"{name}.part"
    try:
        with temporary.open("wb") as out:
            while chunk := file.file.read(1024 * 1024):
                out.write(chunk)
        backup.read_manifest(temporary)
        temporary.replace(target)
    finally:
        temporary.unlink(missing_ok=True)
    return next(b for b in backup.listing() if b["name"] == name)


class Confirm(Body):
    confirm: str


@router.post("/backups/{name}/restore")
def restore_backup(name: str, body: Confirm, request: Request, response: Response, user: CurrentUser, db: DB) -> dict:
    """Replaces all current data. A safety backup of the current state is made first."""
    if body.confirm != "RESTORE":
        raise HTTPException(422, "Type RESTORE to confirm.")
    path = backup.resolve(name)
    backup.read_manifest(path)
    db.commit()
    db.close()
    safety = maintenance.restore(path)
    return {"ok": True, "safety_backup": safety}


@router.delete("/backups/{name}")
def delete_backup(name: str, user: CurrentUser) -> dict:
    backup.resolve(name).unlink()
    return {"ok": True}


# ------------------------------------------------------------ recycle bin
KINDS = {"speaking_answer": SpeakingAnswer, "recording": SpeakingRecording, "writing_answer": WritingAnswer, "attempt": TestAttempt, "word": Vocabulary, "grammar_error": GrammarError, "mock": MockExamination, "task": StudyTask}
Kind = Literal["speaking_answer", "recording", "writing_answer", "attempt", "word", "grammar_error", "mock", "task"]


def _title(kind: str, row) -> str:
    return {"speaking_answer": lambda: row.question.question, "recording": lambda: row.label or f"Recording {row.id}", "writing_answer": lambda: row.question.title, "attempt": lambda: f"{row.skill.capitalize()} attempt",
            "word": lambda: row.word, "grammar_error": lambda: f"{row.original} → {row.corrected}", "mock": lambda: row.title, "task": lambda: row.title}[kind]()


@router.get("/recycle-bin")
def recycle_bin(user: CurrentUser, db: DB) -> list[dict]:
    items = []
    for kind, model in KINDS.items():
        for row in db.scalars(select(model).where(model.user_id == user.id, model.deleted_at.is_not(None)).order_by(model.deleted_at.desc()).limit(200)):
            items.append({"kind": kind, "id": row.id, "title": _title(kind, row)[:200], "deleted_at": row.deleted_at})
    return sorted(items, key=lambda i: i["deleted_at"], reverse=True)


def _deleted(db: DB, user, kind: str, item_id: int):
    row = owned(db, KINDS[kind], item_id, user, deleted=True)
    if row.deleted_at is None:
        raise HTTPException(409, "This item is not in the recycle bin.")
    return row


@router.post("/recycle-bin/{kind}/{item_id}/restore")
def restore_item(kind: Kind, item_id: int, user: CurrentUser, db: DB) -> dict:
    row = _deleted(db, user, kind, item_id)
    if kind == "word" and db.scalar(select(Vocabulary.id).where(Vocabulary.user_id == user.id, Vocabulary.word.ilike(row.word, escape="\\"), Vocabulary.part_of_speech == row.part_of_speech, Vocabulary.deleted_at.is_(None))):
        raise HTTPException(409, "This word is in your list again, so the old entry cannot be restored.")
    row.deleted_at = None
    _rescore(db, user.id, kind, row)
    return {"ok": True}


def _rescore(db: DB, user_id: int, kind: str, row) -> None:
    """Puts the results of a restored item back into the progress history with their original dates."""
    if kind == "attempt" and row.status == "completed" and row.total:
        performance.record(db, user_id, row.skill, "attempt", row.id, band=row.band, accuracy=row.raw_score / row.total, weight=1.0 if row.mode == "exam" else 0.7,
                           details={"raw": row.raw_score, "total": row.total, "section": row.section, "mode": row.mode}, at=row.completed_at)
    elif kind == "speaking_answer" and row.assessments and row.mock_id is None:
        latest = row.assessments[-1]
        performance.record(db, user_id, "speaking", "speaking_answer", row.id, band=latest.overall, method=latest.method, weight=(1.0 if latest.method == "ai" else 0.5) * {1: 0.6, 2: 1.0, 3: 0.8}[row.question.part],
                           details=assessments.speaking_details(row.question.part, latest.details), at=latest.created_at)
    elif kind == "writing_answer" and row.assessments and row.mock_id is None:
        latest = row.assessments[-1]
        performance.record(db, user_id, "writing", "writing_answer", row.id, band=latest.overall, method=latest.method, weight=(1.0 if latest.method == "ai" else 0.5) * (0.6 if row.question.task == 1 else 1.0),
                           details={"task": row.question.task, "category": row.question.category, "words": row.word_count, "criteria": {k: getattr(latest, k) for k in assessments.WRITING}}, at=latest.created_at)
    elif kind == "mock":
        for result in row.results:
            if result.band is None:
                continue
            if result.skill in ("writing", "speaking"):
                performance.record(db, user_id, result.skill, "mock", row.id, band=result.band, method="ai" if result.details.get("method") == "ai" else "local", weight=0.8, details={"mock": row.id}, at=result.completed_at)
            else:
                attempt = db.get(TestAttempt, result.details["attempt_id"])
                if attempt:
                    _rescore(db, user_id, "attempt", attempt)


@router.delete("/recycle-bin/{kind}/{item_id}")
def purge_item(kind: Kind, item_id: int, user: CurrentUser, db: DB) -> dict:
    """Permanent. The interface asks for confirmation first."""
    row = _deleted(db, user, kind, item_id)
    files = []
    if kind == "recording":
        files = [row.file_name]
    elif kind == "speaking_answer":
        files = [r.file_name for r in row.recordings]
    elif kind == "mock":
        files = list(db.scalars(select(SpeakingRecording.file_name).join(SpeakingAnswer).where(SpeakingAnswer.mock_id == row.id)))
    db.delete(row)
    db.commit()
    for name in files:
        (RECORDINGS_DIR / name).unlink(missing_ok=True)
    return {"ok": True}


# ----------------------------------------------------------------- export
def _plain(value):
    return value.isoformat() if isinstance(value, (datetime, date, time)) else value


@router.get("/export")
def export(user: CurrentUser, db: DB) -> Response:
    """All personal data in one readable JSON file. Keys and password hashes are never included."""
    tables = (UserSettings, SpeakingAnswer, SpeakingRecording, SpeakingAssessment, WritingAnswer, WritingAssessment, TestAttempt, ListeningAnswer, ReadingAnswer, SavedPassage, Vocabulary, VocabularyReview, GrammarAnswer, GrammarError,
              MockExamination, StudyPlan, StudyTask, StudySession, PerformanceHistory, AIAssessment)
    content: dict = {"application_version": VERSION, "exported_at": datetime.now().astimezone().isoformat(), "user": {k: _plain(v) for k, v in pick(user, "username", "display_name", "created_at").items()}}
    for model in tables:
        columns = [c.key for c in inspect(model).column_attrs if "encrypted" not in c.key]
        content[model.__tablename__] = [{c: _plain(getattr(row, c)) for c in columns} for row in db.scalars(select(model).where(model.user_id == user.id))]
    return Response(json.dumps(content, ensure_ascii=False, indent=1), media_type="application/json", headers={"Content-Disposition": f'attachment; filename="ielts-export-{VERSION}-{date.today():%Y%m%d}.json"'})
