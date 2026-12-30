"""Listening and reading: tests, attempts, results, highlights."""
from __future__ import annotations

import re
from datetime import timedelta
from typing import Annotated, Any, Literal

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import FileResponse
from pydantic import Field, field_validator
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from ..config import AUDIO_DIR
from ..deps import DB, Body, CurrentUser, owned, pick
from ..models import ReadingQuestion, ReadingTest, SavedPassage, TestAttempt, User, utcnow
from ..services import activity, ai, performance
from ..services.attempts import GRACE, MODELS, attempt_test, attempt_view, create_attempt, expire, finish

router = APIRouter(prefix="/api", tags=["listening and reading"])
Skill = Literal["listening", "reading"]


def load_test(db: Session, user: User, skill: str, test_id: int):
    model = MODELS[skill][0]
    query = select(model).where(model.id == test_id)
    if skill == "reading":
        query = query.where(or_(ReadingTest.user_id.is_(None), ReadingTest.user_id == user.id))
    row = db.scalar(query)
    if row is None:
        raise HTTPException(404, "This test does not exist.")
    return row


# ------------------------------------------------------------------ tests
@router.get("/{skill}/tests")
def tests(skill: Skill, user: CurrentUser, db: DB, ielts_type: Literal["academic", "general"] | None = None) -> list[dict]:
    model = MODELS[skill][0]
    query = select(model).order_by(model.id)
    if skill == "reading":
        query = query.where(or_(ReadingTest.user_id.is_(None), ReadingTest.user_id == user.id), ReadingTest.ielts_type == (ielts_type or user.settings.ielts_type))
    attempts = db.scalars(select(TestAttempt).where(TestAttempt.user_id == user.id, TestAttempt.skill == skill, TestAttempt.deleted_at.is_(None), TestAttempt.mock_id.is_(None)).order_by(TestAttempt.id.desc())).all()
    result = []
    for test in db.scalars(query):
        mine = [a for a in attempts if (a.listening_test_id if skill == "listening" else a.reading_test_id) == test.id]
        counts: dict[int, int] = {}
        types: dict[int, list[str]] = {}
        for q in test.questions:
            counts[q.section] = counts.get(q.section, 0) + 1
            if q.question_type not in types.setdefault(q.section, []):
                types[q.section].append(q.question_type)
        full = [a for a in mine if a.status == "completed" and a.section is None]
        result.append({**pick(test, "id", "title", "description", "total_questions", "source"), "ielts_type": getattr(test, "ielts_type", "both"),
                       "sections": [{"number": n, "title": s["title"], "questions": counts.get(n, 0), "types": types.get(n, []), "seconds": s.get("seconds"),
                                     "words": sum(len(p["text"].split()) for p in s.get("paragraphs", [])) or None,
                                     "best_accuracy": max((a.raw_score / a.total for a in mine if a.section == n and a.status == "completed" and a.total), default=None)} for n, s in enumerate(test.sections, 1)],
                       "best_band": max((a.band for a in full if a.band is not None), default=None), "attempts": len(full),
                       "in_progress": next(({"id": a.id, "section": a.section, "mode": a.mode} for a in mine if a.status == "in_progress"), None)})
    return result


@router.get("/listening/audio/{name}")
def listening_audio(name: str, user: CurrentUser) -> FileResponse:
    if not re.fullmatch(r"listening-\d+-s\d\.mp3", name) or not (AUDIO_DIR / name).is_file():
        raise HTTPException(404, "This recording does not exist.")
    return FileResponse(AUDIO_DIR / name, media_type="audio/mpeg", headers={"Cache-Control": "private, max-age=86400"})


class GeneratePassage(Body):
    ielts_type: Literal["academic", "general"]
    topic: str = Field("", max_length=120)


@router.post("/reading/generate", status_code=201)
def generate_passage(body: GeneratePassage, user: CurrentUser, db: DB) -> dict:
    out = ai.generate_passage(user.settings, body.ielts_type, body.topic.strip())
    passage = " ".join(out.paragraphs).lower()
    # completion answers must be findable in the text; anything else is dropped instead of being marked wrongly
    completions = [c for c in out.completions if c.answer.lower().strip() in passage and "{}" in c.sentence and len(c.answer.split()) <= 3]
    choices = [c for c in out.choices if len(c.options) == 4]
    if len(out.paragraphs) < 4 or len(out.statements) + len(completions) + len(choices) < 8:
        raise ai.AIError("The AI service returned an incomplete passage. Please try again.")
    groups = [{"key": "g1", "type": "true_false_not_given", "instruction": "Do the following statements agree with the information in the passage? Write TRUE, FALSE or NOT GIVEN."},
              {"key": "g2", "type": "sentence_completion", "instruction": "Complete the sentences below. Choose NO MORE THAN THREE WORDS from the passage for each answer."},
              {"key": "g3", "type": "multiple_choice", "instruction": "Choose the correct letter, A, B, C or D."}]
    test = ReadingTest(user_id=user.id, title=out.title[:200], description=f"AI-generated practice passage{': ' + body.topic.strip() if body.topic.strip() else ''}", ielts_type=body.ielts_type, source="ai",
                       sections=[{"title": out.title, "subtitle": out.subtitle, "paragraphs": [{"label": chr(65 + i), "text": p} for i, p in enumerate(out.paragraphs[:26])],
                                  "groups": [g for g, items in zip(groups, (out.statements, completions, choices)) if items]}])
    db.add(test)
    db.flush()
    rows: list[dict] = [{"group_key": "g1", "question_type": "true_false_not_given", "prompt": s.statement, "options": [], "answers": [s.answer], "explanation": s.explanation} for s in out.statements]
    rows += [{"group_key": "g2", "question_type": "sentence_completion", "prompt": c.sentence, "options": [], "answers": [c.answer], "explanation": c.explanation} for c in completions]
    rows += [{"group_key": "g3", "question_type": "multiple_choice", "prompt": c.question, "options": [f"{letter} {re.sub(r'^[A-D][.)] *', '', o)}" for letter, o in zip("ABCD", c.options)], "answers": [c.correct], "explanation": c.explanation} for c in choices]
    db.add_all(ReadingQuestion(test_id=test.id, section=1, number=n, **row) for n, row in enumerate(rows, 1))
    test.total_questions = len(rows)
    db.flush()
    return {"id": test.id, "title": test.title}


@router.delete("/reading/tests/{test_id}")
def delete_generated(test_id: int, user: CurrentUser, db: DB) -> dict:
    row = owned(db, ReadingTest, test_id, user)
    if db.scalar(select(func.count()).select_from(TestAttempt).where(TestAttempt.reading_test_id == row.id)):
        raise HTTPException(409, "This passage has saved attempts, so it cannot be deleted.")
    db.delete(row)
    return {"ok": True}


# --------------------------------------------------------------- attempts
class NewAttempt(Body):
    skill: Skill
    test_id: int
    section: int | None = Field(None, ge=1, le=4)
    mode: Literal["practice", "exam"] = "practice"


class AttemptPatch(Body):
    draft: dict[str, str] | None = None
    flags: list[int] | None = Field(None, max_length=40)
    playback: dict[str, Any] | None = None
    time_spent_seconds: int | None = Field(None, ge=0, le=86400)

    @field_validator("draft")
    @classmethod
    def small(cls, value: dict[str, str] | None) -> dict[str, str] | None:
        if value is not None and (len(value) > 40 or any(not k.isdigit() or len(v) > 200 for k, v in value.items())):
            raise ValueError("The answers are not valid")
        return value

    @field_validator("playback")
    @classmethod
    def compact(cls, value: dict[str, Any] | None) -> dict[str, Any] | None:
        if value is not None and len(str(value)) > 1000:
            raise ValueError("The playback state is not valid")
        return value


@router.post("/attempts", status_code=201)
def start(body: NewAttempt, user: CurrentUser, db: DB) -> dict:
    test = load_test(db, user, body.skill, body.test_id)
    if body.section is not None and body.section > len(test.sections):
        raise HTTPException(422, "This section does not exist.")
    return attempt_view(db, create_attempt(db, user, body.skill, test, section=body.section, mode=body.mode))


@router.get("/attempts")
def attempts(user: CurrentUser, db: DB, skill: Skill, offset: Annotated[int, Query(ge=0)] = 0, limit: Annotated[int, Query(ge=1, le=100)] = 20) -> dict:
    for row in db.scalars(select(TestAttempt).where(TestAttempt.user_id == user.id, TestAttempt.status == "in_progress", TestAttempt.deadline < utcnow()).with_for_update()).all():
        expire(db, row)
    query = select(TestAttempt).where(TestAttempt.user_id == user.id, TestAttempt.skill == skill, TestAttempt.deleted_at.is_(None))
    total = db.scalar(select(func.count()).select_from(query.subquery()))
    rows = db.scalars(query.order_by(TestAttempt.id.desc()).offset(offset).limit(limit)).all()
    return {"total": total, "items": [{**pick(a, "id", "section", "mode", "status", "started_at", "completed_at", "raw_score", "total", "band", "time_spent_seconds", "mock_id", "auto_submitted"), "title": attempt_test(db, a).title} for a in rows]}


@router.get("/attempts/{attempt_id}")
def read_attempt(attempt_id: int, user: CurrentUser, db: DB) -> dict:
    row = owned(db, TestAttempt, attempt_id, user, lock=True)
    expire(db, row)
    return attempt_view(db, row)


@router.patch("/attempts/{attempt_id}")
def autosave(attempt_id: int, body: AttemptPatch, user: CurrentUser, db: DB) -> dict:
    row = owned(db, TestAttempt, attempt_id, user, lock=True)
    if row.status != "in_progress":
        raise HTTPException(409, "This attempt is already finished.")
    if row.deadline and utcnow() > row.deadline + timedelta(seconds=GRACE):
        finish(db, row, automatic=True)
        db.commit()
        raise HTTPException(409, "The time is over. Your answers were submitted automatically.")
    for name, value in body.model_dump(exclude_none=True).items():
        setattr(row, name, max(row.time_spent_seconds, value) if name == "time_spent_seconds" else value)
    return {"ok": True, "saved_at": utcnow()}


class SubmitAttempt(AttemptPatch):
    automatic: bool = False


@router.post("/attempts/{attempt_id}/submit")
def submit(attempt_id: int, body: SubmitAttempt, user: CurrentUser, db: DB) -> dict:
    row = owned(db, TestAttempt, attempt_id, user, lock=True)
    if row.status == "in_progress":
        if not expire(db, row):  # answers sent after the time limit are not accepted
            if body.draft is not None:
                row.draft = body.draft
            if body.time_spent_seconds is not None:
                row.time_spent_seconds = max(row.time_spent_seconds, body.time_spent_seconds)
            finish(db, row, automatic=body.automatic)
    return attempt_view(db, row)


@router.delete("/attempts/{attempt_id}")
def delete_attempt(attempt_id: int, user: CurrentUser, db: DB) -> dict:
    row = owned(db, TestAttempt, attempt_id, user)
    row.deleted_at = utcnow()
    performance.forget(db, user.id, "attempt", row.id)
    return {"ok": True, "recycle_bin": True}


@router.get("/question-types/{skill}")
def question_types(skill: Skill, user: CurrentUser, db: DB) -> list[dict]:
    return activity.question_types(db, user.id, skill)


# ------------------------------------------------------------- highlights
class NewHighlight(Body):
    reading_test_id: int
    section: int = Field(ge=1, le=3)
    paragraph: int = Field(ge=0, le=60)
    start: int = Field(ge=0)
    end: int = Field(ge=1)
    note: str = Field("", max_length=2000)
    kind: Literal["highlight", "passage"] = "highlight"


def highlight_view(row: SavedPassage) -> dict:
    return pick(row, "id", "reading_test_id", "section", "paragraph", "start", "end", "text", "note", "kind", "created_at")


@router.get("/highlights")
def highlights(user: CurrentUser, db: DB, reading_test_id: int | None = None, kind: Literal["highlight", "passage"] | None = None) -> list[dict]:
    query = select(SavedPassage, ReadingTest.title).join(ReadingTest).where(SavedPassage.user_id == user.id).order_by(SavedPassage.id.desc())
    if reading_test_id:
        query = query.where(SavedPassage.reading_test_id == reading_test_id)
    if kind:
        query = query.where(SavedPassage.kind == kind)
    return [{**highlight_view(row), "title": title} for row, title in db.execute(query.limit(500))]


@router.post("/highlights", status_code=201)
def add_highlight(body: NewHighlight, user: CurrentUser, db: DB) -> dict:
    test = load_test(db, user, "reading", body.reading_test_id)
    try:
        text = test.sections[body.section - 1]["paragraphs"][body.paragraph]["text"]
    except IndexError:
        raise HTTPException(422, "This paragraph does not exist.") from None
    if not body.start < body.end <= len(text):
        raise HTTPException(422, "The selection is not valid.")
    row = SavedPassage(user_id=user.id, text=text[body.start:body.end], **body.model_dump())
    db.add(row)
    db.flush()
    return highlight_view(row)


class HighlightPatch(Body):
    note: str = Field(max_length=2000)


@router.patch("/highlights/{highlight_id}")
def note_highlight(highlight_id: int, body: HighlightPatch, user: CurrentUser, db: DB) -> dict:
    row = owned(db, SavedPassage, highlight_id, user)
    row.note = body.note
    return highlight_view(row)


@router.delete("/highlights/{highlight_id}")
def delete_highlight(highlight_id: int, user: CurrentUser, db: DB) -> dict:
    db.delete(owned(db, SavedPassage, highlight_id, user))
    return {"ok": True}
