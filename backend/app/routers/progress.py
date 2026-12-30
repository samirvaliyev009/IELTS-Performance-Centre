"""Dashboard, analytics and study-time tracking."""
from __future__ import annotations

from datetime import date, timedelta
from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import Field
from sqlalchemy import func, select

from ..deps import DB, Body, CurrentUser, pick
from ..models import AIAssessment, StudySession, StudyTask, User, utcnow
from ..services import activity, analytics, performance, planner, recommendations
from ..services.clock import day_range, local_day, today
from .planner import view as task_view

router = APIRouter(prefix="/api", tags=["progress"])
HEARTBEAT = 30


class Heartbeat(Body):
    skill: Literal["dashboard", "speaking", "writing", "listening", "reading", "vocabulary", "grammar", "mock", "planner", "analytics", "settings"]
    seconds: int = Field(ge=1, le=90)


@router.post("/study/heartbeat")
def heartbeat(body: Heartbeat, user: CurrentUser, db: DB) -> dict:
    """Sent while a study page is visible and in use. Extends the current session or starts a new one."""
    now = utcnow()
    db.scalar(select(User.id).where(User.id == user.id).with_for_update())  # two windows must not count the same minute twice
    last = db.scalar(select(StudySession).where(StudySession.user_id == user.id).order_by(StudySession.ended_at.desc(), StudySession.id.desc()).limit(1))
    seconds = min(body.seconds, int((now - last.ended_at).total_seconds())) if last else body.seconds
    if seconds <= 0:
        return {"ok": True}
    if last and last.skill == body.skill and (now - last.ended_at).total_seconds() <= HEARTBEAT * 4 and local_day(last.started_at) == local_day(now):
        last.duration_seconds += seconds
        last.ended_at = now
    else:
        db.add(StudySession(user_id=user.id, skill=body.skill, started_at=now - timedelta(seconds=seconds), ended_at=now, duration_seconds=seconds))
    return {"ok": True}


def checklist(db: DB, user: User) -> dict:
    """Planned tasks of today plus goals whose progress is measured, not ticked."""
    planner.extend(db, user)
    now = today()
    span = day_range(now, now)
    tasks = db.scalars(select(StudyTask).where(StudyTask.user_id == user.id, StudyTask.deleted_at.is_(None), StudyTask.scheduled_date == now).order_by(StudyTask.position, StudyTask.id)).all()
    vocabulary, settings = activity.vocabulary_today(db, user.id), user.settings
    minutes = sum(s for _, _, s in activity.study_seconds(db, user.id, *span)) // 60
    goals = [{"key": "minutes", "title": "Study time", "done": minutes, "target": settings.daily_study_minutes, "unit": "min", "link": ""}]
    if settings.daily_new_words:
        goals.append({"key": "new_words", "title": "New words", "done": vocabulary["new_today"], "target": min(settings.daily_new_words, vocabulary["new_today"] + vocabulary["unseen"]) or settings.daily_new_words, "unit": "words", "link": "/vocabulary/practice"})
    if settings.daily_review_words:
        available = vocabulary["reviewed_today"] + vocabulary["due"]
        goals.append({"key": "reviews", "title": "Vocabulary reviews", "done": vocabulary["reviewed_today"], "target": min(settings.daily_review_words, available), "unit": "cards", "link": "/vocabulary/practice"})
    return {"tasks": [task_view(t) for t in tasks], "goals": goals}


@router.get("/dashboard")
def dashboard(user: CurrentUser, db: DB) -> dict:
    now, settings = today(), user.settings
    estimates = performance.estimates(db, user.id)
    study = activity.study_seconds(db, user.id)
    exercises = activity.completed_exercises(db, user.id)
    totals: dict[str, int] = {}
    for _, skill in exercises:
        totals[skill] = totals.get(skill, 0) + 1
    baseline = analytics.band_progression(db, user.id, analytics.first_activity(db, user), now)
    first = {s: next((p[s] for p in baseline if p[s] is not None), None) for s in (*performance.SKILLS, "overall")}
    data = analytics.report(db, user, now - timedelta(days=89), now)
    exam = settings.exam_date
    return {
        "user": pick(user, "display_name"), "today": now, "exam_date": exam, "days_left": (exam - now).days if exam and exam >= now else None, "estimates": estimates, "first": first,
        "targets": {s: getattr(settings, f"target_{s}") for s in ("overall", *performance.SKILLS)}, "study_minutes": sum(s for _, _, s in study) // 60, "study_minutes_today": sum(s for d, _, s in study if d == now) // 60,
        "exercises": {"total": len(exercises), "by_skill": totals}, "streak": activity.streaks(activity.active_days(db, user.id), now), "recommendations": recommendations.build(db, user), "checklist": checklist(db, user),
        "charts": {k: data[k] for k in ("bands", "daily", "vocabulary", "grammar", "speaking", "writing", "vocabulary_status")},
    }


@router.get("/analytics")
def report(user: CurrentUser, db: DB, range: Literal["7", "30", "90", "180", "all", "custom"] = "30", start: date | None = None, end: date | None = None) -> dict:
    last = today()
    if range == "custom":
        if not start or not end or start > end:
            raise HTTPException(422, "Choose a start date and an end date in the right order.")
        if (end - start).days > 1830:
            raise HTTPException(422, "Choose a period of at most five years.")
        first, last = start, min(end, last) if start <= last else end
    elif range == "all":
        first = max(analytics.first_activity(db, user), last - timedelta(days=1830))
    else:
        first = last - timedelta(days=int(range) - 1)
    return analytics.report(db, user, first, last)


@router.get("/assessments")
def assessments(user: CurrentUser, db: DB, skill: Literal["", "speaking", "writing"] = "", limit: int = 50) -> dict:
    """The complete examiner archive with model and assessment version."""
    query = select(AIAssessment).where(AIAssessment.user_id == user.id)
    if skill:
        query = query.where(AIAssessment.skill == skill)
    total = db.scalar(select(func.count()).select_from(query.subquery()))
    return {"total": total, "items": [pick(a, "id", "skill", "source_id", "original_answer", "corrected_answer", "criterion_scores", "estimated_band", "recommendations", "provider", "model", "assessment_version", "created_at")
                                      for a in db.scalars(query.order_by(AIAssessment.id.desc()).limit(min(max(limit, 1), 200)))]}
