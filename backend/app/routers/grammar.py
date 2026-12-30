from __future__ import annotations

from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Query
from pydantic import Field
from sqlalchemy import case, func, or_, select
from sqlalchemy.dialects.postgresql import distinct_on

from ..deps import DB, Body, CurrentUser, owned, pick
from ..models import (GrammarAnswer, GrammarError, GrammarErrorEvent, GrammarExercise, GrammarTopic, utcnow)
from ..services import activity, ai, error_log
from ..services.clock import today
from ..services.grammar_rules import CATEGORIES
from ..services.marking import check_exercise

router = APIRouter(prefix="/api/grammar", tags=["grammar"])


@router.get("/topics")
def topics(user: CurrentUser, db: DB) -> list[dict]:
    counts = dict(db.execute(select(GrammarExercise.topic_id, func.count()).where(or_(GrammarExercise.user_id.is_(None), GrammarExercise.user_id == user.id)).group_by(GrammarExercise.topic_id)).all())
    accuracy = {r["slug"]: r for r in activity.grammar_topics(db, user.id)}
    errors = activity.error_counts(db, user.id)
    by_slug: dict[str, int] = {}
    for category, count in errors.items():
        if slug := CATEGORIES.get(category):
            by_slug[slug] = by_slug.get(slug, 0) + count
    return [{**pick(t, "slug", "title", "position"), "exercises": counts.get(t.id, 0), "answered": accuracy.get(t.slug, {}).get("answered", 0), "accuracy": accuracy.get(t.slug, {}).get("accuracy"), "own_errors": by_slug.get(t.slug, 0)}
            for t in db.scalars(select(GrammarTopic).order_by(GrammarTopic.position))]


def _topic(db: DB, slug: str) -> GrammarTopic:
    row = db.scalar(select(GrammarTopic).where(GrammarTopic.slug == slug))
    if row is None:
        raise HTTPException(404, "This grammar topic does not exist.")
    return row


@router.get("/topics/{slug}")
def topic(slug: str, user: CurrentUser, db: DB) -> dict:
    row = _topic(db, slug)
    categories = [c for c, s in CATEGORIES.items() if s == slug]
    errors = db.scalars(select(GrammarError).where(GrammarError.user_id == user.id, GrammarError.category.in_(categories), GrammarError.deleted_at.is_(None)).order_by(GrammarError.last_seen_at.desc()).limit(8)).all()
    return {**pick(row, "slug", "title", "explanation", "explanation_az", "rules", "examples", "common_mistakes"), "own_errors": [error_view(e) for e in errors], "ai_ready": ai.configured(user.settings)}


def exercise_view(e: GrammarExercise) -> dict:
    """Answers are sent only after the learner has answered."""
    return pick(e, "id", "exercise_type", "difficulty", "prompt", "options", "source")


@router.get("/topics/{slug}/exercises")
def exercises(slug: str, user: CurrentUser, db: DB, count: Annotated[int, Query(ge=1, le=50)] = 10, kind: Literal["", "choice", "gap", "correction", "transformation"] = "", source: Literal["", "ai"] = "") -> list[dict]:
    """Unanswered items first, then items answered wrongly last time, then the oldest correct ones."""
    row = _topic(db, slug)
    latest = (select(GrammarAnswer.exercise_id, GrammarAnswer.is_correct, GrammarAnswer.answered_at).where(GrammarAnswer.user_id == user.id).ext(distinct_on(GrammarAnswer.exercise_id))
              .order_by(GrammarAnswer.exercise_id, GrammarAnswer.answered_at.desc()).subquery())
    query = select(GrammarExercise).outerjoin(latest, latest.c.exercise_id == GrammarExercise.id).where(GrammarExercise.topic_id == row.id, or_(GrammarExercise.user_id.is_(None), GrammarExercise.user_id == user.id))
    if kind:
        query = query.where(GrammarExercise.exercise_type == kind)
    if source:
        query = query.where(GrammarExercise.source == source)
    rank = case((latest.c.exercise_id.is_(None), 0), (latest.c.is_correct.is_(False), 1), else_=2)
    return [exercise_view(e) for e in db.scalars(query.order_by(rank, latest.c.answered_at.asc().nulls_first(), GrammarExercise.id).limit(count))]


class Generate(Body):
    count: int = Field(8, ge=3, le=15)


@router.post("/topics/{slug}/generate", status_code=201)
def generate(slug: str, body: Generate, user: CurrentUser, db: DB) -> list[dict]:
    row = _topic(db, slug)
    categories = [c for c, s in CATEGORIES.items() if s == slug]
    mistakes = [f"{e.original} → {e.corrected}" for e in db.scalars(select(GrammarError).where(GrammarError.user_id == user.id, GrammarError.category.in_(categories), GrammarError.deleted_at.is_(None))
                                                                    .order_by(GrammarError.occurrences.desc()).limit(10))]
    out = ai.generate_exercises(user.settings, row.title, mistakes, body.count)
    created = []
    for item in out.exercises:
        answers = [a.strip() for a in item.answers if a.strip()]
        if not answers or not item.prompt.strip() or (item.exercise_type == "choice" and (len(item.options) < 2 or not set(answers) <= set(item.options))) or (item.exercise_type == "gap" and "___" not in item.prompt):
            continue
        exercise = GrammarExercise(topic_id=row.id, user_id=user.id, exercise_type=item.exercise_type, difficulty="advanced", prompt=item.prompt.strip(), options=item.options if item.exercise_type == "choice" else [], answers=answers,
                                   explanation=item.explanation, source="ai")
        db.add(exercise)
        created.append(exercise)
    if not created:
        raise ai.AIError("The AI service returned no usable exercises. Please try again.")
    db.flush()
    return [exercise_view(e) for e in created]


class Answer(Body):
    answer: str = Field(min_length=1, max_length=1000)


@router.post("/exercises/{exercise_id}/answer")
def answer(exercise_id: int, body: Answer, user: CurrentUser, db: DB) -> dict:
    row = db.scalar(select(GrammarExercise).where(GrammarExercise.id == exercise_id, or_(GrammarExercise.user_id.is_(None), GrammarExercise.user_id == user.id)))
    if row is None:
        raise HTTPException(404, "This exercise does not exist.")
    correct = check_exercise(row.topic.slug, row.exercise_type, row.prompt, row.answers, body.answer)
    db.add(GrammarAnswer(user_id=user.id, exercise_id=row.id, answer=body.answer, is_correct=correct))
    return {"is_correct": correct, "answers": row.answers, "explanation": row.explanation}


@router.get("/history")
def history(user: CurrentUser, db: DB, slug: str = "", wrong_only: bool = False, offset: Annotated[int, Query(ge=0)] = 0, limit: Annotated[int, Query(ge=1, le=100)] = 25) -> dict:
    query = select(GrammarAnswer, GrammarExercise, GrammarTopic.title).join(GrammarExercise, GrammarExercise.id == GrammarAnswer.exercise_id).join(GrammarTopic, GrammarTopic.id == GrammarExercise.topic_id).where(GrammarAnswer.user_id == user.id)
    if slug:
        query = query.where(GrammarTopic.slug == slug)
    if wrong_only:
        query = query.where(GrammarAnswer.is_correct.is_(False))
    total = db.scalar(select(func.count()).select_from(query.with_only_columns(GrammarAnswer.id).subquery()))
    rows = db.execute(query.order_by(GrammarAnswer.answered_at.desc()).offset(offset).limit(limit)).all()
    return {"total": total, "items": [{**pick(a, "id", "answer", "is_correct", "answered_at"), "prompt": e.prompt, "answers": e.answers, "explanation": e.explanation, "exercise_type": e.exercise_type, "topic": title} for a, e, title in rows]}


# --------------------------------------------------------- error database
def error_view(e: GrammarError) -> dict:
    return {**pick(e, "id", "category", "original", "corrected", "explanation", "occurrences", "first_seen_at", "last_seen_at", "resolved"), "topic_slug": CATEGORIES.get(e.category)}


@router.get("/errors")
def errors(user: CurrentUser, db: DB, category: str = "", resolved: bool | None = None, q: str = "", sort: Literal["recent", "frequent"] = "frequent", offset: Annotated[int, Query(ge=0)] = 0, limit: Annotated[int, Query(ge=1, le=100)] = 25) -> dict:
    query = select(GrammarError).where(GrammarError.user_id == user.id, GrammarError.deleted_at.is_(None))
    if category:
        query = query.where(GrammarError.category == category)
    if resolved is not None:
        query = query.where(GrammarError.resolved.is_(resolved))
    if q.strip():
        query = query.where(or_(GrammarError.original.icontains(q.strip(), autoescape=True), GrammarError.corrected.icontains(q.strip(), autoescape=True)))
    total = db.scalar(select(func.count()).select_from(query.subquery()))
    order = [GrammarError.occurrences.desc(), GrammarError.last_seen_at.desc()] if sort == "frequent" else [GrammarError.last_seen_at.desc()]
    return {"total": total, "items": [error_view(e) for e in db.scalars(query.order_by(*order, GrammarError.id).offset(offset).limit(limit))]}


@router.get("/errors/summary")
def error_summary(user: CurrentUser, db: DB) -> dict:
    """Recurring weaknesses: all-time totals and the 60-day trend."""
    now = today()
    return {"categories": [{"category": c, "count": n, "topic_slug": CATEGORIES.get(c)} for c, n in activity.error_counts(db, user.id).most_common()],
            "trends": activity.error_trends(db, user.id, now - activity.timedelta(days=59), now), "all_categories": list(CATEGORIES)}


class ManualError(Body):
    original: str = Field(min_length=1, max_length=500)
    corrected: str = Field(min_length=1, max_length=500)
    category: str
    explanation: str = Field("", max_length=1000)


@router.post("/errors", status_code=201)
def add_error(body: ManualError, user: CurrentUser, db: DB) -> dict:
    if body.category not in CATEGORIES:
        raise HTTPException(422, "Choose one of the listed categories.")
    if body.original.strip() == body.corrected.strip():
        raise HTTPException(422, "The corrected version is the same as the original.")
    error_log.log_errors(db, user.id, [body.model_dump()], "manual", None)
    key = error_log.fingerprint(body.category, body.original, body.corrected)
    return error_view(db.scalar(select(GrammarError).where(GrammarError.user_id == user.id, GrammarError.fingerprint == key)))  # type: ignore[arg-type]


class ErrorPatch(Body):
    resolved: bool


@router.patch("/errors/{error_id}")
def patch_error(error_id: int, body: ErrorPatch, user: CurrentUser, db: DB) -> dict:
    row = owned(db, GrammarError, error_id, user)
    row.resolved = body.resolved
    return error_view(row)


@router.get("/errors/{error_id}/events")
def error_events(error_id: int, user: CurrentUser, db: DB) -> list[dict]:
    row = owned(db, GrammarError, error_id, user)
    return [pick(e, "source_type", "source_id", "occurred_at") for e in db.scalars(select(GrammarErrorEvent).where(GrammarErrorEvent.error_id == row.id).order_by(GrammarErrorEvent.occurred_at.desc()).limit(50))]


@router.delete("/errors/{error_id}")
def delete_error(error_id: int, user: CurrentUser, db: DB) -> dict:
    owned(db, GrammarError, error_id, user).deleted_at = utcnow()
    return {"ok": True, "recycle_bin": True}
