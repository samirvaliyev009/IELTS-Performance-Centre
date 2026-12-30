"""Listening and reading attempts: timing, marking and what the browser may see at each stage."""
from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import ListeningAnswer, ListeningQuestion, ListeningTest, ReadingAnswer, ReadingQuestion, ReadingTest, TestAttempt, User, utcnow
from . import performance
from .marking import is_correct
from .scoring import raw_to_band

GRACE = 15  # seconds for the browser's own automatic submission to arrive
CHECK_TIME = 120  # time to check the answers after the last listening section
MODELS: dict[str, tuple[Any, Any, Any]] = {"listening": (ListeningTest, ListeningQuestion, ListeningAnswer), "reading": (ReadingTest, ReadingQuestion, ReadingAnswer)}


def attempt_test(db: Session, attempt: TestAttempt):
    return db.get(ListeningTest, attempt.listening_test_id) if attempt.skill == "listening" else db.get(ReadingTest, attempt.reading_test_id)


def attempt_questions(test, attempt: TestAttempt) -> list:
    return [q for q in test.questions if attempt.section is None or q.section == attempt.section]


def create_attempt(db: Session, user: User, skill: str, test, *, section: int | None, mode: str, mock_id: int | None = None) -> TestAttempt:
    deadline: datetime | None = None
    if mode == "exam":
        if skill == "listening":
            seconds = sum(s["seconds"] for n, s in enumerate(test.sections, 1) if section in (None, n)) + CHECK_TIME + 5 * (4 if section is None else 1)
        else:
            seconds = 3600 if section is None and len(test.sections) > 1 else 1200
        deadline = utcnow() + timedelta(seconds=seconds)
    row = TestAttempt(user_id=user.id, skill=skill, section=section, mode=mode, mock_id=mock_id, deadline=deadline, **{f"{skill}_test_id": test.id})
    db.add(row)
    db.flush()
    return row


def finish(db: Session, attempt: TestAttempt, *, automatic: bool = False) -> None:
    """Marks the autosaved answers. Runs once: the caller holds a row lock."""
    if attempt.status == "completed":
        return
    test = attempt_test(db, attempt)
    questions = attempt_questions(test, attempt)
    answer_model = MODELS[attempt.skill][2]
    raw = 0
    for q in questions:
        given = attempt.draft.get(str(q.number), "")
        correct = is_correct(q.question_type, given, q.answers)
        raw += correct
        db.add(answer_model(user_id=attempt.user_id, attempt_id=attempt.id, question_id=q.id, answer=given, is_correct=correct))
    now = utcnow()
    attempt.completed_at = min(now, attempt.deadline) if attempt.deadline else now
    attempt.raw_score, attempt.total, attempt.status, attempt.auto_submitted = raw, len(questions), "completed", automatic
    if attempt.section is None and len(questions) == 40:
        attempt.band = raw_to_band(attempt.skill, raw, getattr(test, "ielts_type", "academic"))
    if attempt.mode == "exam":
        attempt.time_spent_seconds = int((attempt.completed_at - attempt.started_at).total_seconds())
    db.flush()
    if not any(v.strip() for v in attempt.draft.values()):
        return  # opened but never answered: this says nothing about the learner's level
    performance.record(db, attempt.user_id, attempt.skill, "attempt", attempt.id, band=attempt.band, accuracy=raw / len(questions), weight=1.0 if attempt.mode == "exam" else 0.7,
                       details={"raw": raw, "total": len(questions), "section": attempt.section, "mode": attempt.mode}, at=attempt.completed_at)


def expire(db: Session, attempt: TestAttempt) -> bool:
    """Finishes an exam whose time ran out while the application was closed."""
    if attempt.status == "in_progress" and attempt.deadline and utcnow() > attempt.deadline + timedelta(seconds=GRACE):
        finish(db, attempt, automatic=True)
        return True
    return False


def attempt_view(db: Session, attempt: TestAttempt) -> dict:
    """While a test is running, neither answers nor transcripts are sent to the browser."""
    test = attempt_test(db, attempt)
    done = attempt.status == "completed"
    questions = attempt_questions(test, attempt)
    given = {}
    if done:
        model = MODELS[attempt.skill][2]
        given = {a.question_id: a for a in db.scalars(select(model).where(model.attempt_id == attempt.id))}
    sections = []
    for number, section in enumerate(test.sections, 1):
        if attempt.section not in (None, number):
            continue
        part = {k: v for k, v in section.items() if k != "transcript" or done}
        sections.append({**part, "number": number})
    items = []
    for q in questions:
        item = {"id": q.id, "number": q.number, "section": q.section, "group_key": q.group_key, "type": q.question_type, "prompt": q.prompt, "options": q.options}
        if done:
            saved = given.get(q.id)
            item |= {"answers": q.answers, "explanation": q.explanation, "given": saved.answer if saved else "", "is_correct": bool(saved and saved.is_correct)}
        items.append(item)
    data = {**{name: getattr(attempt, name) for name in ("id", "skill", "section", "mode", "status", "flags", "playback", "started_at", "deadline", "completed_at", "time_spent_seconds", "raw_score", "total", "band", "auto_submitted", "mock_id")},
            "draft": attempt.draft, "server_now": utcnow(), "test": {"id": test.id, "title": test.title, "ielts_type": getattr(test, "ielts_type", "both")}, "sections": sections, "questions": items}
    if done:
        types: dict[str, list[int]] = {}
        for item in items:
            entry = types.setdefault(item["type"], [0, 0])
            entry[0] += 1
            entry[1] += item["is_correct"]
        data["by_type"] = sorted(({"type": t, "answered": n, "correct": c, "accuracy": round(c / n, 3)} for t, (n, c) in types.items()), key=lambda x: x["accuracy"])
        data["by_section"] = [{"section": s["number"], "title": s["title"], "correct": sum(i["is_correct"] for i in items if i["section"] == s["number"]), "total": sum(1 for i in items if i["section"] == s["number"])} for s in sections]
    return data
