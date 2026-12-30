"""Chart data. Every number is computed from stored activity; empty periods stay empty."""
from __future__ import annotations

from collections import Counter, defaultdict
from datetime import date, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..models import GrammarAnswer, PerformanceHistory, SpeakingRecording, StudyTask, TestAttempt, User, Vocabulary, WritingAnswer
from . import activity
from .clock import day_range, local_day, today
from .performance import SKILLS, weighted_estimate
from .scoring import overall_band, round_overall


def band_progression(db: Session, user_id: int, first: date, last: date) -> list[dict]:
    """Estimated bands after each day with a new result. Earlier results are used as history for the first point."""
    _, end = day_range(first, last)
    rows = db.execute(select(PerformanceHistory.recorded_at, PerformanceHistory.skill, PerformanceHistory.band, PerformanceHistory.weight).where(
        PerformanceHistory.user_id == user_id, PerformanceHistory.band.is_not(None), PerformanceHistory.skill.in_(SKILLS), PerformanceHistory.recorded_at < end)
        .order_by(PerformanceHistory.recorded_at, PerformanceHistory.id)).all()
    history: dict[str, list[tuple[float, float]]] = defaultdict(list)
    by_day: dict[date, list] = defaultdict(list)
    for row in rows:
        by_day[local_day(row.recorded_at)].append(row)
    points = []
    for day in sorted(by_day):
        for row in by_day[day]:
            history[row.skill].insert(0, (row.band, row.weight))
        if day < first:
            continue
        point: dict = {"date": day.isoformat()}
        for skill in SKILLS:
            value = weighted_estimate(history[skill])
            point[skill] = round_overall(value) if value is not None else None
            point[f"{skill}_raw"] = round(value, 2) if value is not None else None
        point["overall"] = overall_band(*[point[s] for s in ("listening", "reading", "writing", "speaking")]) if all(point[s] is not None for s in SKILLS) else None
        point["overall_raw"] = round(sum(point[f"{s}_raw"] for s in SKILLS) / 4, 2) if point["overall"] is not None else None
        points.append(point)
    return points


def _period(db: Session, user_id: int, first: date, last: date) -> dict:
    span = day_range(first, last)
    rows = db.execute(select(PerformanceHistory.skill, func.avg(PerformanceHistory.band), func.avg(PerformanceHistory.accuracy)).where(
        PerformanceHistory.user_id == user_id, PerformanceHistory.recorded_at >= span[0], PerformanceHistory.recorded_at < span[1]).group_by(PerformanceHistory.skill)).all()
    done = activity.completed_exercises(db, user_id, *span)
    reviews = activity.review_days(db, user_id, *span)
    return {"from": first.isoformat(), "to": last.isoformat(), "minutes": round(sum(s for _, _, s in activity.study_seconds(db, user_id, *span)) / 60), "exercises": len(done), "reviews": len(reviews),
            "new_words": sum(1 for _, new in reviews if new), "bands": {s: round(float(b), 2) for s, b, _ in rows if b is not None}, "accuracy": {s: round(float(a), 3) for s, _, a in rows if a is not None}}


def comparisons(db: Session, user_id: int) -> dict:
    """Last 7 and 30 days against the 7 and 30 days before."""
    now = today()
    return {name: {"current": _period(db, user_id, now - timedelta(days=n - 1), now), "previous": _period(db, user_id, now - timedelta(days=2 * n - 1), now - timedelta(days=n))} for name, n in (("week", 7), ("month", 30))}


def first_activity(db: Session, user: User) -> date:
    moments = [user.created_at, db.scalar(select(func.min(PerformanceHistory.recorded_at)).where(PerformanceHistory.user_id == user.id))]
    return min(local_day(m) for m in moments if m is not None)


def report(db: Session, user: User, first: date, last: date) -> dict:
    span = day_range(first, last)
    days = [first + timedelta(days=i) for i in range((last - first).days + 1)]

    study: dict[date, Counter] = defaultdict(Counter)
    for day, skill, seconds in activity.study_seconds(db, user.id, *span):
        study[day][skill] += seconds
    done = activity.group_by_day(activity.completed_exercises(db, user.id, *span))
    reviews = Counter(d for d, _ in activity.review_days(db, user.id, *span))
    daily = [{"date": d.isoformat(), "minutes": round(sum(study[d].values()) / 60, 1), "exercises": sum(done[d].values()), "reviews": reviews[d],
              **{f"min_{skill}": round(seconds / 60, 1) for skill, seconds in study[d].items()}} for d in days]
    totals = sum((done[d] for d in days), Counter())

    results = db.scalars(select(PerformanceHistory).where(PerformanceHistory.user_id == user.id, PerformanceHistory.recorded_at >= span[0], PerformanceHistory.recorded_at < span[1])
                         .order_by(PerformanceHistory.recorded_at)).all()
    speaking = [{"date": local_day(r.recorded_at).isoformat(), "band": r.band, "method": r.method, "id": r.source_id, "part": r.details.get("part"), "wpm": r.details.get("wpm"), "words": r.details.get("words"),
                 "fillers_per_100": round((r.details.get("fillers") or 0) * 100 / r.details["words"], 1) if r.details.get("words") and r.details.get("wpm") else None,
                 "long_pauses": r.details.get("long_pauses"), **{k: v for k, v in (r.details.get("criteria") or {}).items()}} for r in results if r.source_type == "speaking_answer"]
    writing = [{"date": local_day(r.recorded_at).isoformat(), "band": r.band, "method": r.method, "id": r.source_id, "task": r.details.get("task"), "category": r.details.get("category"), "words": r.details.get("words"),
                **{k: v for k, v in (r.details.get("criteria") or {}).items()}} for r in results if r.source_type == "writing_answer"]
    tests = [{"date": local_day(a.completed_at).isoformat(), "skill": a.skill, "raw": a.raw_score, "total": a.total, "accuracy": round(a.raw_score / a.total, 3), "band": a.band, "minutes": round(a.time_spent_seconds / 60, 1), "mode": a.mode, "id": a.id}
             for a in db.scalars(select(TestAttempt).where(TestAttempt.user_id == user.id, TestAttempt.deleted_at.is_(None), TestAttempt.status == "completed", TestAttempt.completed_at >= span[0], TestAttempt.completed_at < span[1])
                                 .order_by(TestAttempt.completed_at)) if a.total]

    grammar: dict[date, list[int]] = defaultdict(lambda: [0, 0])
    for moment, correct in db.execute(select(GrammarAnswer.answered_at, GrammarAnswer.is_correct).where(GrammarAnswer.user_id == user.id, GrammarAnswer.answered_at >= span[0], GrammarAnswer.answered_at < span[1])):
        grammar[local_day(moment)][0] += 1
        grammar[local_day(moment)][1] += bool(correct)

    words = db.execute(select(Vocabulary.added_at, Vocabulary.first_learned_at, Vocabulary.status, Vocabulary.last_reviewed_at).where(Vocabulary.user_id == user.id, Vocabulary.deleted_at.is_(None))).all()
    added, learned = Counter(local_day(w.added_at) for w in words), Counter(local_day(w.first_learned_at) for w in words if w.first_learned_at)
    vocabulary, total_added, total_learned = [], sum(n for d, n in added.items() if d < first), sum(n for d, n in learned.items() if d < first)
    for day in days:
        total_added, total_learned = total_added + added[day], total_learned + learned[day]
        vocabulary.append({"date": day.isoformat(), "saved": total_added, "studied": total_learned})

    recorded = db.execute(select(SpeakingRecording.created_at, SpeakingRecording.duration_seconds).where(SpeakingRecording.user_id == user.id, SpeakingRecording.deleted_at.is_(None), SpeakingRecording.status == "saved",
                                                                                                        SpeakingRecording.created_at >= span[0], SpeakingRecording.created_at < span[1])).all()
    recording_days: Counter[date] = Counter()
    for moment, seconds in recorded:
        recording_days[local_day(moment)] += seconds
    written = db.execute(select(WritingAnswer.submitted_at, WritingAnswer.word_count).where(WritingAnswer.user_id == user.id, WritingAnswer.deleted_at.is_(None), WritingAnswer.submitted_at.is_not(None),
                                                                                          WritingAnswer.submitted_at >= span[0], WritingAnswer.submitted_at < span[1]).order_by(WritingAnswer.submitted_at)).all()
    tasks = Counter(db.scalars(select(StudyTask.status).where(StudyTask.user_id == user.id, StudyTask.deleted_at.is_(None), StudyTask.scheduled_date.between(first, min(last, today())))).all())

    return {
        "from": first.isoformat(), "to": last.isoformat(), "bands": band_progression(db, user.id, first, last), "daily": daily, "exercise_totals": dict(totals),
        "plan": {"planned": sum(tasks.values()), "completed": tasks["completed"], "skipped": tasks["skipped"]},
        "speaking": speaking, "writing": writing, "tests": tests, "vocabulary": vocabulary, "vocabulary_status": dict(Counter(w.status for w in words)),
        "grammar": [{"date": d.isoformat(), "answered": n, "accuracy": round(c / n, 3)} for d, (n, c) in sorted(grammar.items())], "grammar_topics": activity.grammar_topics(db, user.id, *span),
        "errors": [{"category": c, "count": n} for c, n in activity.error_counts(db, user.id, *span).most_common()], "error_trends": activity.error_trends(db, user.id, first, last),
        "question_types": {s: activity.question_types(db, user.id, s, *span) for s in ("listening", "reading")},
        "recording_minutes": [{"date": d.isoformat(), "minutes": round(s / 60, 1)} for d, s in sorted(recording_days.items())],
        "writing_words": [{"date": local_day(m).isoformat(), "words": n} for m, n in written],
        "comparisons": comparisons(db, user.id),
    }
