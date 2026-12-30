"""Spaced repetition with a configurable ladder of intervals (days)."""
from __future__ import annotations

from datetime import datetime, timedelta

from ..models import UserSettings, Vocabulary, utcnow

RATINGS = ("again", "hard", "good", "easy")


def next_step(stage: int, rating: str, intervals: list[int]) -> tuple[int, int]:
    """Returns (new stage, interval in days). Stage n means the n-th rung of the ladder was reached; 0 = relearn today."""
    top = len(intervals)
    if rating == "again":
        return 0, 0
    if rating == "hard":
        stage = max(stage, 1)
        return stage, max(1, round(intervals[stage - 1] * 0.6))
    stage = min(top, stage + (2 if rating == "easy" else 1))
    return stage, intervals[stage - 1]


def apply(word: Vocabulary, rating: str, settings: UserSettings, now: datetime | None = None) -> tuple[int, int, bool]:
    """Update the card; returns (previous interval, new interval, whether it was a new word)."""
    now = now or utcnow()
    intervals = [int(x) for x in settings.srs_intervals] or [1, 3, 7, 14, 30, 60]
    previous, was_new = word.interval_days, word.status == "new"
    word.stage, word.interval_days = next_step(word.stage, rating, intervals)
    if rating == "again":
        word.lapses += 0 if was_new else 1
        word.status, word.due_at = "learning", now + timedelta(minutes=10)
    else:
        word.due_at = now + timedelta(days=word.interval_days)
        word.status = "mastered" if word.interval_days >= settings.srs_mastered_days else "reviewing" if word.interval_days >= 7 else "learning"
    word.first_learned_at = word.first_learned_at or now
    word.last_reviewed_at = now
    return previous, word.interval_days, was_new
