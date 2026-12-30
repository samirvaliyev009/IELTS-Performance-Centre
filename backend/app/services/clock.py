"""Local-calendar helpers. The app runs on the learner's own computer, so "today" means that computer's day."""
from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone


def today() -> date:
    return datetime.now().astimezone().date()


def local_day(moment: datetime) -> date:
    return moment.astimezone().date()


def day_start(day: date) -> datetime:
    """Local midnight as an aware UTC datetime (correct across daylight-saving changes)."""
    return datetime.combine(day, time.min).astimezone().astimezone(timezone.utc)


def day_range(first: date, last: date) -> tuple[datetime, datetime]:
    """Half-open UTC interval that covers the local days first..last."""
    return day_start(first), day_start(last + timedelta(days=1))
