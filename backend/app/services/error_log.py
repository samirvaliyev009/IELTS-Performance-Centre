"""Personal grammar-error database: one row per distinct mistake, one event per repeat."""
from __future__ import annotations

import hashlib
import re

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from ..models import GrammarError, GrammarErrorEvent, utcnow


def fingerprint(category: str, original: str, corrected: str) -> str:
    def norm(text: str) -> str:
        return re.sub(r"\s+", " ", text.strip().lower())
    return hashlib.sha256(f"{category}|{norm(original)}|{norm(corrected)}".encode()).hexdigest()


def log_errors(db: Session, user_id: int, errors: list[dict], source_type: str, source_id: int | None) -> None:
    """Replaces the events of an earlier assessment of the same answer, so re-assessing never double-counts."""
    if source_id is not None:
        forget_source(db, user_id, source_type, source_id)
    now = utcnow()
    for item in errors:
        if not item["original"].strip() or item["original"].strip() == item["corrected"].strip():
            continue
        key = fingerprint(item["category"], item["original"], item["corrected"])
        row = db.scalar(select(GrammarError).where(GrammarError.user_id == user_id, GrammarError.fingerprint == key))
        if row is None:
            row = GrammarError(user_id=user_id, fingerprint=key, category=item["category"], original=item["original"].strip(), corrected=item["corrected"].strip(),
                               explanation=item.get("explanation", ""), occurrences=0, first_seen_at=now)
            db.add(row)
            db.flush()
        row.occurrences += 1
        row.last_seen_at, row.resolved, row.deleted_at = now, False, None
        db.add(GrammarErrorEvent(user_id=user_id, error_id=row.id, source_type=source_type, source_id=source_id, occurred_at=now))
    db.flush()


def forget_source(db: Session, user_id: int, source_type: str, source_id: int) -> None:
    events = db.scalars(select(GrammarErrorEvent).where(GrammarErrorEvent.user_id == user_id, GrammarErrorEvent.source_type == source_type, GrammarErrorEvent.source_id == source_id)).all()
    for event in events:
        row = db.get(GrammarError, event.error_id)
        if row:
            row.occurrences -= 1
        db.delete(event)
    db.flush()
    db.execute(delete(GrammarError).where(GrammarError.user_id == user_id, GrammarError.occurrences <= 0))
