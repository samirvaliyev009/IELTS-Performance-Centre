"""Mock examinations: composition, stage control and results. Every band here is a practice estimate."""
from __future__ import annotations

import random
from datetime import datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import flag_modified

from ..models import (ListeningTest, MockExamination, MockExamResult, ReadingTest, SpeakingAnswer, SpeakingQuestion, TestAttempt, User, WritingAnswer, WritingQuestion, utcnow)
from . import ai, assessments, error_log, performance
from .attempts import attempt_view, create_attempt, finish
from .local_analysis import count_words
from .scoring import overall_band, writing_band

ORDER = ("listening", "reading", "writing", "speaking")
MINUTES = {"listening": 32, "reading": 60, "writing": 60, "speaking": 14}
GRACE = timedelta(seconds=20)


def _least_used(db: Session, user: User, model, column, *conditions) -> int:
    """The item this learner has met least often; ties are broken at random."""
    source = SpeakingAnswer if model is SpeakingQuestion else WritingAnswer if model is WritingQuestion else TestAttempt
    rows = db.execute(select(model.id, func.count(source.id)).outerjoin(source, (column == model.id) & (source.user_id == user.id)).where(model.user_id.is_(None) if hasattr(model, "user_id") else True, *conditions).group_by(model.id)).all()
    if not rows:
        raise ValueError("no material")
    fewest = min(n for _, n in rows)
    return random.choice([i for i, n in rows if n == fewest])


def compose(db: Session, user: User, skills: list[str], ielts_type: str) -> list[dict]:
    stages: list[dict] = []
    for skill in ORDER:
        if skill not in skills:
            continue
        stage: dict = {"skill": skill, "status": "pending", "minutes": MINUTES[skill]}
        if skill == "listening":
            stage["test_id"] = _least_used(db, user, ListeningTest, TestAttempt.listening_test_id)
            seconds = sum(s["seconds"] for s in db.get(ListeningTest, stage["test_id"]).sections)  # type: ignore[union-attr]
            stage["minutes"] = round(seconds / 60) + 2
        elif skill == "reading":
            stage["test_id"] = _least_used(db, user, ReadingTest, TestAttempt.reading_test_id, ReadingTest.ielts_type == ielts_type)
        elif skill == "writing":
            stage["question_ids"] = [_least_used(db, user, WritingQuestion, WritingAnswer.question_id, WritingQuestion.task == 1, WritingQuestion.ielts_type == ielts_type),
                                     _least_used(db, user, WritingQuestion, WritingAnswer.question_id, WritingQuestion.task == 2)]
        else:
            topics = random.sample(list(db.scalars(select(SpeakingQuestion.topic).where(SpeakingQuestion.part == 1, SpeakingQuestion.user_id.is_(None)).distinct())), 2)
            part1: list[int] = []
            for topic in topics:
                ids = list(db.scalars(select(SpeakingQuestion.id).where(SpeakingQuestion.part == 1, SpeakingQuestion.topic == topic, SpeakingQuestion.user_id.is_(None))))
                part1 += random.sample(ids, min(4, len(ids)))
            card = _least_used(db, user, SpeakingQuestion, SpeakingAnswer.question_id, SpeakingQuestion.part == 2)
            part3 = list(db.scalars(select(SpeakingQuestion.id).where(SpeakingQuestion.parent_id == card).order_by(SpeakingQuestion.id)))[:5]
            stage["question_ids"] = [*part1, card, *part3]
        stages.append(stage)
    return stages


def current(mock: MockExamination) -> dict | None:
    stages = mock.config["stages"]
    return stages[mock.stage_index] if mock.status == "in_progress" and mock.stage_index < len(stages) else None


def _touch(mock: MockExamination) -> None:
    flag_modified(mock, "config")


def deadline(stage: dict) -> datetime | None:
    return datetime.fromisoformat(stage["deadline"]) if stage.get("deadline") else None


def writing_closed(db: Session, answer: WritingAnswer) -> bool:
    mock = db.get(MockExamination, answer.mock_id) if answer.mock_id else None
    if mock is None:
        return False
    stage = next((s for s in mock.config["stages"] if s["skill"] == "writing"), None)
    limit = deadline(stage) if stage else None
    return stage is None or stage["status"] != "running" or (limit is not None and utcnow() > limit + GRACE)


def start_stage(db: Session, user: User, mock: MockExamination) -> None:
    stage = current(mock)
    if stage is None or stage["status"] != "pending":
        return
    if stage["skill"] in ("listening", "reading"):
        test = db.get(ListeningTest if stage["skill"] == "listening" else ReadingTest, stage["test_id"])
        attempt = create_attempt(db, user, stage["skill"], test, section=None, mode="exam", mock_id=mock.id)
        stage["attempt_id"], stage["deadline"] = attempt.id, attempt.deadline.isoformat()  # type: ignore[union-attr]
    else:
        model = WritingAnswer if stage["skill"] == "writing" else SpeakingAnswer
        rows = [model(user_id=user.id, question_id=q, mock_id=mock.id) for q in stage["question_ids"]]
        db.add_all(rows)
        db.flush()
        stage["answer_ids"] = [r.id for r in rows]
        if stage["skill"] == "writing":
            stage["deadline"] = (utcnow() + timedelta(minutes=stage["minutes"])).isoformat()
    stage["status"], stage["started_at"] = "running", utcnow().isoformat()
    _touch(mock)
    db.flush()


def _result(db: Session, mock: MockExamination, skill: str, **values) -> MockExamResult:
    row = db.scalar(select(MockExamResult).where(MockExamResult.mock_id == mock.id, MockExamResult.skill == skill))
    if row is None:
        row = MockExamResult(mock_id=mock.id, skill=skill)
        db.add(row)
    for name, value in values.items():
        setattr(row, name, value)
    row.completed_at = utcnow()
    db.flush()
    return row


def _writing(db: Session, user: User, mock: MockExamination, stage: dict, method: str) -> None:
    answers = [db.get(WritingAnswer, i) for i in stage["answer_ids"]]
    tasks = []
    for answer in answers:
        assert answer is not None
        answer.submitted_at = answer.submitted_at or utcnow()
        entry = {"task": answer.question.task, "answer_id": answer.id, "words": answer.word_count, "title": answer.question.title}
        if answer.word_count >= 20:
            assessment = assessments.assess_writing_answer(db, user.settings, answer, method)
            entry |= {"band": assessment.overall, "method": assessment.method, "criteria": {k: c["band"] for k, c in assessment.details["criteria"].items()}, "recommendations": assessment.details["recommendations"][:3],
                      "notice": assessment.details.get("notice")}
        else:
            answer.status = "submitted"
            entry |= {"band": 0.0 if answer.word_count == 0 else 1.0, "method": "rule", "criteria": {}, "recommendations": ["Always write something for both tasks: a missing answer costs more than a weak one."]}
        tasks.append(entry)
    band = writing_band(tasks[0]["band"], tasks[1]["band"])
    methods = {t["method"] for t in tasks}
    _result(db, mock, "writing", band=band, raw_score=None, details={"tasks": tasks})
    if any(t["words"] for t in tasks):
        performance.record(db, user.id, "writing", "mock", mock.id, band=band, method="ai" if methods == {"ai"} else "local", weight=1.5 if methods == {"ai"} else 0.8, details={"mock": mock.id, "criteria": tasks[1]["criteria"]})


def _speaking(db: Session, user: User, mock: MockExamination, stage: dict, method: str) -> None:
    answers = [a for i in stage["answer_ids"] if (a := db.get(SpeakingAnswer, i)) is not None]
    spoken = [a for a in answers if count_words(a.transcript) >= 3]
    for answer in answers:
        answer.status = "assessed" if answer in spoken else "draft"
    summary: dict = {"questions": len(answers), "answered": len(spoken), "answers": [{"answer_id": a.id, "part": a.question.part, "question": a.question.question, "words": count_words(a.transcript)} for a in answers]}
    if not spoken:
        _result(db, mock, "speaking", band=None, raw_score=None, details=summary | {"note": "No answer with a transcript was saved, so Speaking could not be estimated."})
        return
    result = assessments.run_speaking(user.settings, spoken, method)
    assessments.store_audit(db, user.id, "speaking", spoken[0].id, "\n\n".join(a.transcript for a in spoken), result)
    error_log.log_errors(db, user.id, result["errors"], "mock_speaking", mock.id)
    _result(db, mock, "speaking", band=result["overall"], raw_score=None, details=summary | {"text": "\n\n".join(a.transcript for a in spoken), "method": result["method"], "assessment": result, "criteria": {k: c["band"] for k, c in result["criteria"].items()}, "notice": result.get("notice")})
    performance.record(db, user.id, "speaking", "mock", mock.id, band=result["overall"], method=result["method"], weight=1.5 if result["method"] == "ai" else 0.8, details=assessments.speaking_details(None, result))


def assess_stage(db: Session, user: User, mock: MockExamination, stage: dict, method: str) -> None:
    if stage["skill"] in ("listening", "reading"):
        attempt = db.scalar(select(TestAttempt).where(TestAttempt.id == stage["attempt_id"]).with_for_update().execution_options(populate_existing=True))
        assert attempt is not None
        finish(db, attempt, automatic=True)
        view = attempt_view(db, attempt)
        _result(db, mock, stage["skill"], raw_score=attempt.raw_score, band=attempt.band, details={"attempt_id": attempt.id, "total": attempt.total, "by_type": view["by_type"], "by_section": view["by_section"], "minutes": round(attempt.time_spent_seconds / 60, 1)})
    elif stage["skill"] == "writing":
        _writing(db, user, mock, stage, method)
    else:
        _speaking(db, user, mock, stage, method)


def complete_stage(db: Session, user: User, mock: MockExamination, method: str = "auto") -> None:
    stage = current(mock)
    if stage is None or stage["status"] not in ("running", "assessing"):
        return
    stage["status"] = "assessing"  # committed first: if the assessment is interrupted, it can simply be repeated
    _touch(mock)
    db.commit()
    assess_stage(db, user, mock, stage, method)
    stage["status"], stage["completed_at"] = "completed", utcnow().isoformat()
    mock.stage_index += 1
    if mock.stage_index >= len(mock.config["stages"]):
        mock.status, mock.completed_at = "completed", utcnow()
    _touch(mock)
    db.flush()


def expire(db: Session, user: User, mock: MockExamination) -> bool:
    """Closes a stage whose time ran out while the window was closed. Uses the fast offline assessment."""
    stage = current(mock)
    limit = deadline(stage) if stage and stage["status"] == "running" else None
    if limit is None or utcnow() <= limit + GRACE:
        return False
    complete_stage(db, user, mock, "local")
    return True


def overall(mock: MockExamination) -> float | None:
    bands = {r.skill: r.band for r in mock.results}
    return overall_band(*[bands[s] for s in ("listening", "reading", "writing", "speaking")]) if all(bands.get(s) is not None for s in ORDER) else None


def recommendations(mock: MockExamination, user: User) -> list[str]:
    items: list[str] = []
    bands = {r.skill: r for r in mock.results}
    gaps = sorted(((getattr(user.settings, f"target_{s}") - r.band, s) for s, r in bands.items() if r.band is not None), reverse=True)
    for gap, skill in gaps[:2]:
        if gap > 0:
            items.append(f"{skill.capitalize()} is {gap:g} {'band' if gap <= 1 else 'bands'} below your target. Give it the largest share of study time next week.")
    for skill in ("listening", "reading"):
        weak = [t for t in (bands[skill].details.get("by_type", []) if skill in bands else []) if t["accuracy"] < 0.65]
        if weak:
            items.append(f"In {skill}, practise {weak[0]['type'].replace('_', ' ')} questions: {weak[0]['correct']} of {weak[0]['answered']} were correct.")
    if "writing" in bands:
        items += [r for t in bands["writing"].details["tasks"] for r in t["recommendations"][:2]]
    if "speaking" in bands and "assessment" in bands["speaking"].details:
        items += bands["speaking"].details["assessment"]["recommendations"][:2]
    return list(dict.fromkeys(items))[:8]


def ai_ready(user: User) -> bool:
    return ai.configured(user.settings)
