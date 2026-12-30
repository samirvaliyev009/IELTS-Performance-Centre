"""Weekly study template, task generation and rescheduling."""
from __future__ import annotations

from collections import Counter
from datetime import date, timedelta

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from ..models import StudyPlan, StudyTask, User
from .clock import today

HORIZON_DAYS = 14
LINKS = {"speaking": "/speaking", "writing": "/writing", "listening": "/listening", "reading": "/reading", "vocabulary": "/vocabulary/practice", "grammar": "/grammar", "mock": "/mock-exams", "analytics": "/analytics", "general": ""}


def _item(title: str, skill: str, share: float, link: str = "") -> dict:
    return {"title": title, "skill": skill, "share": share, "link": link or LINKS[skill]}


WEEK = {
    "0": [_item("Speaking Part 1", "speaking", 0.35, "/speaking/part1"), _item("Vocabulary: new words and reviews", "vocabulary", 0.25), _item("Grammar unit", "grammar", 0.4)],
    "1": [_item("Writing Task 2 essay", "writing", 0.5, "/writing/task2"), _item("Reading passage", "reading", 0.5)],
    "2": [_item("Speaking Part 2 cue card", "speaking", 0.4, "/speaking/part2"), _item("Listening section", "listening", 0.6)],
    "3": [_item("Writing Task 1", "writing", 0.6, "/writing/task1"), _item("Vocabulary: new words and reviews", "vocabulary", 0.4)],
    "4": [_item("Speaking Part 3 discussion", "speaking", 0.5, "/speaking/part3"), _item("Grammar unit", "grammar", 0.5)],
    "5": [_item("Full mock exam", "mock", 1.0)],
    "6": [_item("Review this week's mistakes", "grammar", 0.6, "/grammar/errors"), _item("Analyse your progress", "analytics", 0.4)],
}


def default_template(daily_minutes: int) -> dict[str, list[dict]]:
    def minutes(item: dict) -> int:
        return 170 if item["skill"] == "mock" else max(10, round(daily_minutes * item["share"] / 5) * 5)
    return {day: [{"title": i["title"], "skill": i["skill"], "minutes": minutes(i), "link": i["link"]} for i in items] for day, items in WEEK.items()}


def active_plan(db: Session, user: User) -> StudyPlan | None:
    return db.scalar(select(StudyPlan).where(StudyPlan.user_id == user.id, StudyPlan.active).order_by(StudyPlan.id.desc()).limit(1))


def extend(db: Session, user: User) -> None:
    """Creates plan tasks up to the horizon exactly once per day; deleting a task therefore keeps it deleted."""
    plan = db.scalar(select(StudyPlan).where(StudyPlan.user_id == user.id, StudyPlan.active).order_by(StudyPlan.id.desc()).limit(1).with_for_update())
    if plan is None:
        return
    first = max(today(), (plan.generated_until + timedelta(days=1)) if plan.generated_until else today())
    last = today() + timedelta(days=HORIZON_DAYS - 1)
    if user.settings.exam_date and user.settings.exam_date >= today():
        last = min(last, user.settings.exam_date - timedelta(days=1))
    day = first
    while day <= last:
        for position, item in enumerate(plan.template.get(str(day.weekday()), [])):
            db.add(StudyTask(user_id=user.id, plan_id=plan.id, title=item["title"], skill=item["skill"], minutes=item["minutes"], link=item.get("link", ""), scheduled_date=day, original_date=day,
                             source="plan", position=position))
        plan.generated_until = day
        day += timedelta(days=1)
    db.flush()


def replace_template(db: Session, user: User, template: dict, name: str) -> StudyPlan:
    """New weekly plan: finished, moved and personal tasks stay; untouched future plan tasks are rebuilt."""
    plan = active_plan(db, user)
    if plan is None:
        plan = StudyPlan(user_id=user.id, name=name, template=template)
        db.add(plan)
        db.flush()
    else:
        plan.name, plan.template = name, template
        db.execute(delete(StudyTask).where(StudyTask.plan_id == plan.id, StudyTask.status == "pending", StudyTask.scheduled_date >= today(), StudyTask.original_date == StudyTask.scheduled_date))
    done_today = db.scalar(select(StudyTask.id).where(StudyTask.plan_id == plan.id, StudyTask.scheduled_date == today(), StudyTask.status != "pending").limit(1))
    plan.generated_until = today() if done_today else None
    db.flush()
    extend(db, user)
    return plan


def reschedule_overdue(db: Session, user: User, spread: bool) -> int:
    """Moves unfinished tasks from past days to today, or to the least busy days of the coming week."""
    start = today()
    overdue = db.scalars(select(StudyTask).where(StudyTask.user_id == user.id, StudyTask.deleted_at.is_(None), StudyTask.status == "pending", StudyTask.scheduled_date < start).order_by(StudyTask.scheduled_date, StudyTask.id)).all()
    if not overdue:
        return 0
    load: Counter[date] = Counter({start + timedelta(days=i): 0 for i in range(7)})
    for task in db.scalars(select(StudyTask).where(StudyTask.user_id == user.id, StudyTask.deleted_at.is_(None), StudyTask.scheduled_date.between(start, start + timedelta(days=6)))):
        load[task.scheduled_date] += task.minutes
    for task in overdue:
        day = min(load, key=lambda d: (load[d], d)) if spread else start
        task.original_date = task.original_date or task.scheduled_date
        task.scheduled_date = day
        load[day] += task.minutes
    return len(overdue)
