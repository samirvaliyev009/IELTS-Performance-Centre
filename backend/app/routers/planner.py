from __future__ import annotations

from datetime import date, timedelta
from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import Field, field_validator
from sqlalchemy import select

from ..deps import DB, Body, CurrentUser, owned, pick
from ..models import StudyTask, utcnow
from ..services import planner, recommendations
from ..services.clock import today

router = APIRouter(prefix="/api/planner", tags=["planner"])
SkillName = Literal["speaking", "writing", "listening", "reading", "vocabulary", "grammar", "mock", "analytics", "general"]


def view(t: StudyTask) -> dict:
    return pick(t, "id", "title", "notes", "skill", "link", "minutes", "scheduled_date", "original_date", "status", "completed_at", "source", "position")


def _internal(value: str) -> str:
    if value and (not value.startswith("/") or value.startswith("//")):
        raise ValueError("Links must point to a page of this application")
    return value


class PlanItem(Body):
    title: str = Field(min_length=1, max_length=300)
    skill: SkillName
    minutes: int = Field(ge=5, le=480)
    link: str = Field("", max_length=200)
    check_link = field_validator("link")(classmethod(lambda cls, v: _internal(v)))


class PlanBody(Body):
    name: str = Field("My weekly plan", min_length=1, max_length=120)
    template: dict[Literal["0", "1", "2", "3", "4", "5", "6"], list[PlanItem]]


class NewTask(Body):
    title: str = Field(min_length=1, max_length=300)
    notes: str = Field("", max_length=4000)
    skill: SkillName = "general"
    minutes: int = Field(30, ge=5, le=480)
    scheduled_date: date
    link: str = Field("", max_length=200)
    source: Literal["personal", "recommendation"] = "personal"
    check_link = field_validator("link")(classmethod(lambda cls, v: _internal(v)))


class TaskPatch(Body):
    title: str | None = Field(None, min_length=1, max_length=300)
    notes: str | None = Field(None, max_length=4000)
    skill: SkillName | None = None
    minutes: int | None = Field(None, ge=5, le=480)
    scheduled_date: date | None = None
    status: Literal["pending", "completed", "skipped"] | None = None


@router.get("")
def overview(user: CurrentUser, db: DB) -> dict:
    planner.extend(db, user)
    plan = planner.active_plan(db, user)
    overdue = db.scalars(select(StudyTask).where(StudyTask.user_id == user.id, StudyTask.deleted_at.is_(None), StudyTask.status == "pending", StudyTask.scheduled_date < today()).order_by(StudyTask.scheduled_date)).all()
    exam = user.settings.exam_date
    return {"plan": {"name": plan.name, "template": plan.template} if plan else None, "default_template": planner.default_template(user.settings.daily_study_minutes), "today": today(), "exam_date": exam,
            "days_left": (exam - today()).days if exam and exam >= today() else None, "daily_study_minutes": user.settings.daily_study_minutes, "overdue": [view(t) for t in overdue], "recommendations": recommendations.build(db, user)}


@router.put("/plan")
def save_plan(body: PlanBody, user: CurrentUser, db: DB) -> dict:
    template = {day: [i.model_dump() for i in items] for day, items in body.template.items()}
    if not any(template.values()):
        raise HTTPException(422, "Add at least one task to your weekly plan.")
    planner.replace_template(db, user, {str(d): template.get(str(d), []) for d in range(7)}, body.name.strip())  # type: ignore[call-overload]
    return overview(user, db)


@router.get("/tasks")
def tasks(start: date, end: date, user: CurrentUser, db: DB) -> list[dict]:
    if not 0 <= (end - start).days <= 92:
        raise HTTPException(422, "Choose a period of at most three months.")
    planner.extend(db, user)
    return [view(t) for t in db.scalars(select(StudyTask).where(StudyTask.user_id == user.id, StudyTask.deleted_at.is_(None), StudyTask.scheduled_date.between(start, end)).order_by(StudyTask.scheduled_date, StudyTask.position, StudyTask.id))]


@router.post("/tasks", status_code=201)
def add_task(body: NewTask, user: CurrentUser, db: DB) -> dict:
    row = StudyTask(user_id=user.id, original_date=body.scheduled_date, position=100, **body.model_dump())
    db.add(row)
    db.flush()
    return view(row)


@router.patch("/tasks/{task_id}")
def patch_task(task_id: int, body: TaskPatch, user: CurrentUser, db: DB) -> dict:
    row = owned(db, StudyTask, task_id, user)
    values = body.model_dump(exclude_none=True)
    if "status" in values:
        row.completed_at = utcnow() if values["status"] == "completed" else None
    for name, value in values.items():
        setattr(row, name, value)
    return view(row)


@router.delete("/tasks/{task_id}")
def delete_task(task_id: int, user: CurrentUser, db: DB) -> dict:
    owned(db, StudyTask, task_id, user).deleted_at = utcnow()
    return {"ok": True, "recycle_bin": True}


class Reschedule(Body):
    strategy: Literal["today", "spread"] = "spread"


@router.post("/reschedule-overdue")
def reschedule(body: Reschedule, user: CurrentUser, db: DB) -> dict:
    return {"moved": planner.reschedule_overdue(db, user, spread=body.strategy == "spread")}


@router.get("/week")
def week(start: date, user: CurrentUser, db: DB) -> dict:
    first = start - timedelta(days=start.weekday())
    items = tasks(first, first + timedelta(days=6), user, db)
    return {"start": first, "days": [{"date": first + timedelta(days=i), "tasks": [t for t in items if t["scheduled_date"] == first + timedelta(days=i)]} for i in range(7)],
            "planned_minutes": sum(t["minutes"] for t in items if t["status"] != "skipped"), "completed_minutes": sum(t["minutes"] for t in items if t["status"] == "completed")}
