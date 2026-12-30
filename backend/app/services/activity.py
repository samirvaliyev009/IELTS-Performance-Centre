"""Facts about what the learner did: study minutes, completed exercises, question-type accuracy, streaks."""
from __future__ import annotations

from collections import Counter, defaultdict
from datetime import date, datetime, timedelta

from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from ..models import (GrammarAnswer, GrammarError, GrammarErrorEvent, GrammarExercise, GrammarTopic, ListeningAnswer, ListeningQuestion, ReadingAnswer, ReadingQuestion, SpeakingAnswer,
                      StudySession, TestAttempt, Vocabulary, VocabularyReview, WritingAnswer)
from .clock import day_range, local_day, today
from .local_analysis import count_words


def _between(column, start: datetime | None, end: datetime | None):
    conditions = []
    if start is not None:
        conditions.append(column >= start)
    if end is not None:
        conditions.append(column < end)
    return conditions


def study_seconds(db: Session, user_id: int, start: datetime | None = None, end: datetime | None = None) -> list[tuple[date, str, int]]:
    rows = db.execute(select(StudySession.started_at, StudySession.skill, StudySession.duration_seconds)
                      .where(StudySession.user_id == user_id, *_between(StudySession.started_at, start, end))).all()
    totals: Counter[tuple[date, str]] = Counter()
    for started, skill, seconds in rows:
        totals[(local_day(started), skill)] += seconds
    return [(day, skill, seconds) for (day, skill), seconds in sorted(totals.items())]


def completed_exercises(db: Session, user_id: int, start: datetime | None = None, end: datetime | None = None) -> list[tuple[date, str]]:
    """One entry for each finished exercise: a speaking answer, an essay or letter, a test or section, a grammar item."""
    items: list[tuple[datetime, str]] = []
    items += [(t, "speaking") for t in db.scalars(select(SpeakingAnswer.updated_at).where(SpeakingAnswer.user_id == user_id, SpeakingAnswer.deleted_at.is_(None), SpeakingAnswer.status == "assessed",
                                                                                      *_between(SpeakingAnswer.updated_at, start, end)))]
    items += [(t, "writing") for t in db.scalars(select(WritingAnswer.submitted_at).where(WritingAnswer.user_id == user_id, WritingAnswer.deleted_at.is_(None), WritingAnswer.submitted_at.is_not(None),
                                                                                    *_between(WritingAnswer.submitted_at, start, end)))]
    items += [(t, s) for t, s in db.execute(select(TestAttempt.completed_at, TestAttempt.skill).where(TestAttempt.user_id == user_id, TestAttempt.deleted_at.is_(None), TestAttempt.status == "completed",
                                                                                                     *_between(TestAttempt.completed_at, start, end)))]
    items += [(t, "grammar") for t in db.scalars(select(GrammarAnswer.answered_at).where(GrammarAnswer.user_id == user_id, *_between(GrammarAnswer.answered_at, start, end)))]
    return [(local_day(t), skill) for t, skill in items]


def review_days(db: Session, user_id: int, start: datetime | None = None, end: datetime | None = None) -> list[tuple[date, bool]]:
    return [(local_day(t), new) for t, new in db.execute(select(VocabularyReview.reviewed_at, VocabularyReview.was_new).where(VocabularyReview.user_id == user_id, *_between(VocabularyReview.reviewed_at, start, end)))]


def active_days(db: Session, user_id: int) -> set[date]:
    """A day counts for the streak with at least five minutes of study or one finished exercise or review."""
    minutes: Counter[date] = Counter()
    for day, _, seconds in study_seconds(db, user_id):
        minutes[day] += seconds
    return {d for d, s in minutes.items() if s >= 300} | {d for d, _ in completed_exercises(db, user_id)} | {d for d, _ in review_days(db, user_id)}


def streaks(days: set[date], now: date | None = None) -> dict:
    now = now or today()
    cursor = now if now in days else now - timedelta(days=1)
    current = 0
    while cursor in days:
        current, cursor = current + 1, cursor - timedelta(days=1)
    longest = run = 0
    previous = None
    for day in sorted(days):
        run = run + 1 if previous and day - previous == timedelta(days=1) else 1
        longest, previous = max(longest, run), day
    return {"current": current, "longest": longest, "active_today": now in days}


def question_types(db: Session, user_id: int, skill: str, start: datetime | None = None, end: datetime | None = None) -> list[dict]:
    answer, question = (ListeningAnswer, ListeningQuestion) if skill == "listening" else (ReadingAnswer, ReadingQuestion)
    rows = db.execute(
        select(question.question_type, func.count(), func.sum(case((answer.is_correct, 1), else_=0)))
        .join(question, question.id == answer.question_id).join(TestAttempt, TestAttempt.id == answer.attempt_id)
        .where(answer.user_id == user_id, TestAttempt.deleted_at.is_(None), *_between(TestAttempt.completed_at, start, end))
        .group_by(question.question_type)).all()
    return sorted(({"type": t, "answered": n, "correct": int(c), "accuracy": round(c / n, 3)} for t, n, c in rows), key=lambda r: r["accuracy"])


def grammar_topics(db: Session, user_id: int, start: datetime | None = None, end: datetime | None = None) -> list[dict]:
    rows = db.execute(
        select(GrammarTopic.slug, GrammarTopic.title, func.count(), func.sum(case((GrammarAnswer.is_correct, 1), else_=0)))
        .join(GrammarExercise, GrammarExercise.topic_id == GrammarTopic.id).join(GrammarAnswer, GrammarAnswer.exercise_id == GrammarExercise.id)
        .where(GrammarAnswer.user_id == user_id, *_between(GrammarAnswer.answered_at, start, end)).group_by(GrammarTopic.slug, GrammarTopic.title)).all()
    return sorted(({"slug": s, "title": t, "answered": n, "accuracy": round(c / n, 3)} for s, t, n, c in rows), key=lambda r: r["accuracy"])


def error_counts(db: Session, user_id: int, start: datetime | None = None, end: datetime | None = None) -> Counter:
    rows = db.execute(select(GrammarError.category, func.count()).join(GrammarErrorEvent, GrammarErrorEvent.error_id == GrammarError.id)
                      .where(GrammarErrorEvent.user_id == user_id, GrammarError.deleted_at.is_(None), *_between(GrammarErrorEvent.occurred_at, start, end)).group_by(GrammarError.category)).all()
    return Counter({c: n for c, n in rows})


def words_assessed(db: Session, user_id: int, start: datetime | None = None, end: datetime | None = None) -> int:
    """Words spoken or written in assessed answers: the denominator for error rates."""
    spoken = db.scalars(select(SpeakingAnswer.transcript).where(SpeakingAnswer.user_id == user_id, SpeakingAnswer.status == "assessed", SpeakingAnswer.deleted_at.is_(None),
                                                               *_between(SpeakingAnswer.updated_at, start, end))).all()
    written = db.scalar(select(func.coalesce(func.sum(WritingAnswer.word_count), 0)).where(WritingAnswer.user_id == user_id, WritingAnswer.status == "assessed", WritingAnswer.deleted_at.is_(None),
                                                                                         *_between(WritingAnswer.submitted_at, start, end)))
    return sum(count_words(t) for t in spoken) + int(written or 0)


def error_trends(db: Session, user_id: int, first: date, last: date) -> list[dict]:
    """Top five mistakes of the period; the second half is compared with the first half, per 1,000 assessed words."""
    middle = first + (last - first) / 2
    old, new = day_range(first, middle), day_range(middle + timedelta(days=1), last) if middle < last else day_range(last, last)
    before, after = error_counts(db, user_id, *old), error_counts(db, user_id, *new)
    words_before, words_after = words_assessed(db, user_id, *old), words_assessed(db, user_id, *new)
    result = []
    for category, total in (before + after).most_common(5):
        rate_before = before[category] * 1000 / words_before if words_before else None
        rate_after = after[category] * 1000 / words_after if words_after else None
        trend = "not enough data"
        if words_before >= 100 and words_after >= 100 and rate_before is not None and rate_after is not None:
            change = rate_after - rate_before
            trend = "stable" if abs(change) <= max(0.15 * rate_before, 0.5) else "improving" if change < 0 else "worsening"
        result.append({"category": category, "count": total, "before": before[category], "after": after[category], "rate_before": None if rate_before is None else round(rate_before, 1),
                       "rate_after": None if rate_after is None else round(rate_after, 1), "trend": trend})
    return result


def vocabulary_today(db: Session, user_id: int) -> dict:
    now = today()
    start, end = day_range(now, now)
    new = db.scalar(select(func.count(func.distinct(VocabularyReview.vocabulary_id))).where(VocabularyReview.user_id == user_id, VocabularyReview.was_new, *_between(VocabularyReview.reviewed_at, start, end))) or 0
    reviewed = db.scalar(select(func.count(func.distinct(VocabularyReview.vocabulary_id))).where(VocabularyReview.user_id == user_id, VocabularyReview.was_new.is_(False), *_between(VocabularyReview.reviewed_at, start, end))) or 0
    due = db.scalar(select(func.count()).select_from(Vocabulary).where(Vocabulary.user_id == user_id, Vocabulary.deleted_at.is_(None), Vocabulary.status != "new", Vocabulary.due_at < end)) or 0
    unseen = db.scalar(select(func.count()).select_from(Vocabulary).where(Vocabulary.user_id == user_id, Vocabulary.deleted_at.is_(None), Vocabulary.status == "new")) or 0
    return {"new_today": new, "reviewed_today": reviewed, "due": due, "unseen": unseen}


def group_by_day(entries: list[tuple[date, str]]) -> dict[date, Counter]:
    grouped: dict[date, Counter] = defaultdict(Counter)
    for day, skill in entries:
        grouped[day][skill] += 1
    return grouped
