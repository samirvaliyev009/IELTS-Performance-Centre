from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..deps import DB, Body, CurrentUser, owned, pick
from ..models import MockExamination, SpeakingAnswer, SpeakingQuestion, TestAttempt, User, WritingAnswer, WritingQuestion, utcnow
from ..services import mocks, performance
from ..services.attempts import attempt_view
from ..services.local_analysis import count_words
from .speaking import question_view as speaking_question
from .writing import question_view as writing_question

router = APIRouter(prefix="/api/mocks", tags=["mock exams"])
TITLES = {"academic": "Full Academic mock exam", "general": "Full General Training mock exam", "listening": "Listening exam", "reading": "Reading exam", "writing": "Writing exam", "speaking": "Speaking exam", "custom": "Custom practice exam"}


class NewMock(Body):
    kind: Literal["academic", "general", "listening", "reading", "writing", "speaking", "custom"]
    ielts_type: Literal["academic", "general"] = "academic"
    skills: list[Literal["listening", "reading", "writing", "speaking"]] = Field(default_factory=list, max_length=4)


class Method(Body):
    method: Literal["auto", "ai", "local"] = "auto"


def _summary(mock: MockExamination) -> dict:
    return {**pick(mock, "id", "title", "kind", "ielts_type", "status", "stage_index", "started_at", "completed_at"), "skills": [s["skill"] for s in mock.config["stages"]],
            "bands": {r.skill: r.band for r in mock.results}, "overall": mocks.overall(mock)}


def view(db: Session, user: User, mock: MockExamination) -> dict:
    data = _summary(mock) | {"stages": mock.config["stages"], "server_now": utcnow(), "ai_ready": mocks.ai_ready(user), "material": None}
    stage = mocks.current(mock)
    if stage and stage["status"] in ("running", "assessing"):
        if stage["skill"] in ("listening", "reading"):
            data["material"] = attempt_view(db, db.get(TestAttempt, stage["attempt_id"]))  # type: ignore[arg-type]
        elif stage["skill"] == "writing":
            rows = [db.get(WritingAnswer, i) for i in stage["answer_ids"]]
            data["material"] = [{**pick(a, "id", "text", "word_count", "revision", "time_spent_seconds"), "question": writing_question(db.get(WritingQuestion, a.question_id))} for a in rows if a]  # type: ignore[arg-type]
        else:
            answers = [db.get(SpeakingAnswer, i) for i in stage["answer_ids"]]
            data["material"] = [{"id": a.id, "transcript": a.transcript, "words": count_words(a.transcript), "input_mode": a.input_mode, "recorded": any(r.status == "saved" and r.deleted_at is None for r in a.recordings),
                                 "question": speaking_question(db.get(SpeakingQuestion, a.question_id))} for a in answers if a]  # type: ignore[arg-type]
    if mock.results:
        targets = {s: getattr(user.settings, f"target_{s}") for s in mocks.ORDER}
        data["report"] = {"results": [pick(r, "skill", "raw_score", "band", "details", "completed_at") for r in mock.results], "targets": targets | {"overall": user.settings.target_overall},
                          "recommendations": mocks.recommendations(mock, user), "disclaimer": "These bands are practice estimates. They are not official IELTS results and may differ from a real exam."}
    return data


@router.get("")
def history(user: CurrentUser, db: DB) -> list[dict]:
    return [_summary(m) for m in db.scalars(select(MockExamination).where(MockExamination.user_id == user.id, MockExamination.deleted_at.is_(None)).order_by(MockExamination.id.desc()))]


@router.post("", status_code=201)
def create(body: NewMock, user: CurrentUser, db: DB) -> dict:
    if body.kind in ("academic", "general"):
        skills, ielts_type = list(mocks.ORDER), body.kind
    elif body.kind == "custom":
        skills, ielts_type = list(dict.fromkeys(body.skills)), body.ielts_type
        if not skills:
            raise HTTPException(422, "Choose at least one skill.")
    else:
        skills, ielts_type = [body.kind], body.ielts_type
    mock = MockExamination(user_id=user.id, title=TITLES[body.kind], kind=body.kind, ielts_type=ielts_type, config={"stages": mocks.compose(db, user, skills, ielts_type)})
    db.add(mock)
    db.flush()
    return view(db, user, mock)


@router.get("/{mock_id}")
def read(mock_id: int, user: CurrentUser, db: DB) -> dict:
    mock = owned(db, MockExamination, mock_id, user, lock=True)
    if mocks.expire(db, user, mock):
        db.refresh(mock)
    return view(db, user, mock)


@router.post("/{mock_id}/start")
def start(mock_id: int, user: CurrentUser, db: DB) -> dict:
    mock = owned(db, MockExamination, mock_id, user, lock=True)
    mocks.start_stage(db, user, mock)
    return view(db, user, mock)


@router.post("/{mock_id}/complete")
def complete(mock_id: int, body: Method, user: CurrentUser, db: DB) -> dict:
    mock = owned(db, MockExamination, mock_id, user, lock=True)
    mocks.complete_stage(db, user, mock, body.method)
    db.refresh(mock)
    return view(db, user, mock)


@router.post("/{mock_id}/reassess/{skill}")
def reassess(mock_id: int, skill: Literal["writing", "speaking"], body: Method, user: CurrentUser, db: DB) -> dict:
    mock = owned(db, MockExamination, mock_id, user)
    stage = next((s for s in mock.config["stages"] if s["skill"] == skill and s["status"] == "completed"), None)
    if stage is None:
        raise HTTPException(409, "This part of the exam is not finished yet.")
    mocks.assess_stage(db, user, mock, stage, body.method)
    db.flush()
    db.refresh(mock)
    return view(db, user, mock)


@router.post("/{mock_id}/abandon")
def abandon(mock_id: int, user: CurrentUser, db: DB) -> dict:
    mock = owned(db, MockExamination, mock_id, user, lock=True)
    if mock.status == "in_progress":
        mock.status = "abandoned"
    return _summary(mock)


@router.delete("/{mock_id}")
def delete(mock_id: int, user: CurrentUser, db: DB) -> dict:
    mock = owned(db, MockExamination, mock_id, user)
    mock.deleted_at = utcnow()
    performance.forget(db, user.id, "mock", mock.id)
    for attempt in db.scalars(select(TestAttempt).where(TestAttempt.mock_id == mock.id)):
        performance.forget(db, user.id, "attempt", attempt.id)
    return {"ok": True, "recycle_bin": True}
