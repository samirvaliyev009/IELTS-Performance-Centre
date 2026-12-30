from __future__ import annotations

from typing import Annotated, Any, Literal

from fastapi import APIRouter, HTTPException, Query
from pydantic import Field
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, selectinload

from ..deps import DB, Body, CurrentUser, owned, pick
from ..models import User, WritingAnswer, WritingAssessment, WritingQuestion, utcnow
from ..services import ai, assessments, mocks, performance
from ..services.local_analysis import count_words

router = APIRouter(prefix="/api/writing", tags=["writing"])
TASK1_ACADEMIC = ["Line graph", "Bar chart", "Pie chart", "Table", "Map", "Process diagram", "Mixed charts"]
TASK1_GENERAL = ["Formal letter", "Semi-formal letter", "Informal letter"]
TASK2 = ["Opinion essay", "Discussion essay", "Advantages and disadvantages", "Problem and solution", "Direct question", "Two-part question"]


def visible(user: User):
    return or_(WritingQuestion.user_id.is_(None), WritingQuestion.user_id == user.id)


def question_view(q: WritingQuestion) -> dict:
    return pick(q, "id", "task", "ielts_type", "category", "title", "prompt", "visual", "source")


def assessment_view(a: WritingAssessment) -> dict:
    return pick(a, "id", "method", "task_achievement", "coherence_cohesion", "lexical_resource", "grammatical_range", "overall", "details", "created_at")


def answer_view(a: WritingAnswer, full: bool = True) -> dict:
    latest = a.assessments[-1] if a.assessments else None
    data = {**pick(a, "id", "word_count", "time_spent_seconds", "revision", "status", "submitted_at", "mock_id", "created_at", "updated_at"), "overall": latest.overall if latest else None, "method": latest.method if latest else None}
    if full:
        return {**data, "text": a.text, "question": question_view(a.question), "assessment": assessment_view(latest) if latest else None, "assessment_count": len(a.assessments)}
    return {**data, "excerpt": a.text[:160], "question": {k: v for k, v in question_view(a.question).items() if k != "visual"}}


def load_question(db: Session, user: User, question_id: int) -> WritingQuestion:
    row = db.scalar(select(WritingQuestion).where(WritingQuestion.id == question_id, visible(user)))
    if row is None:
        raise HTTPException(404, "This question does not exist.")
    return row


@router.get("/categories")
def categories(user: CurrentUser) -> dict:
    return {"task1_academic": TASK1_ACADEMIC, "task1_general": TASK1_GENERAL, "task2": TASK2}


@router.get("/questions")
def questions(user: CurrentUser, db: DB, task: Annotated[int, Query(ge=1, le=2)], ielts_type: Literal["academic", "general"] | None = None, category: str | None = None) -> list[dict]:
    query = select(WritingQuestion).where(WritingQuestion.task == task, visible(user)).order_by(WritingQuestion.id)
    if task == 1:
        query = query.where(WritingQuestion.ielts_type == (ielts_type or user.settings.ielts_type))
    if category:
        query = query.where(WritingQuestion.category == category)
    best = dict(db.execute(select(WritingAnswer.question_id, func.max(WritingAssessment.overall)).join(WritingAssessment, WritingAssessment.answer_id == WritingAnswer.id)
                           .where(WritingAnswer.user_id == user.id, WritingAnswer.deleted_at.is_(None)).group_by(WritingAnswer.question_id)).all())
    drafts = set(db.scalars(select(WritingAnswer.question_id).where(WritingAnswer.user_id == user.id, WritingAnswer.status == "draft", WritingAnswer.word_count > 0, WritingAnswer.mock_id.is_(None), WritingAnswer.deleted_at.is_(None))))
    return [{**question_view(q), "best_band": best.get(q.id), "answered": q.id in best, "draft": q.id in drafts} for q in db.scalars(query)]


@router.get("/questions/{question_id}")
def question(question_id: int, user: CurrentUser, db: DB) -> dict:
    return question_view(load_question(db, user, question_id))


@router.get("/questions/{question_id}/model")
def model(question_id: int, user: CurrentUser, db: DB) -> dict:
    row = load_question(db, user, question_id)
    return {"model_answer": row.model_answer, "words": count_words(row.model_answer), "vocabulary": row.vocabulary}


class CustomQuestion(Body):
    task: Literal[1, 2]
    ielts_type: Literal["academic", "general"] = "academic"
    category: str = Field(max_length=40)
    title: str = Field("", max_length=200)
    prompt: str = Field(min_length=20, max_length=4000)


class Generate(Body):
    task: Literal[1, 2]
    ielts_type: Literal["academic", "general"] = "academic"
    category: str = Field(max_length=40)
    topic: str = Field("", max_length=120)


def _check_category(task: int, ielts_type: str, category: str) -> None:
    allowed = TASK2 if task == 2 else TASK1_ACADEMIC if ielts_type == "academic" else TASK1_GENERAL
    if category not in allowed:
        raise HTTPException(422, "Choose one of the listed question types.")


@router.post("/questions", status_code=201)
def add_question(body: CustomQuestion, user: CurrentUser, db: DB) -> dict:
    _check_category(body.task, body.ielts_type, body.category)
    title = body.title.strip() or " ".join(body.prompt.split()[:7]) + "…"
    row = WritingQuestion(user_id=user.id, task=body.task, ielts_type="both" if body.task == 2 else body.ielts_type, category=body.category, title=title, prompt=body.prompt.strip(), source="custom")
    db.add(row)
    db.flush()
    return question_view(row)


def _visual(out: Any) -> dict | None:
    """Turns generated chart data into the format of the bundled charts; None when it is inconsistent."""
    v, size = out.visual, len(out.visual.labels)
    if not size or not v.series or any(len(s.values) != size for s in v.series):
        return None
    if v.kind == "pie":
        return {"type": "pie", "title": v.title, "unit": v.unit, "pies": [{"title": s.name, "data": [{"name": n, "value": x} for n, x in zip(v.labels, s.values)]} for s in v.series]}
    if v.kind == "table":
        return {"type": "table", "title": v.title, "columns": [v.unit or "", *[s.name for s in v.series]], "rows": [[label, *[s.values[i] for s in v.series]] for i, label in enumerate(v.labels)]}
    return {"type": v.kind, "title": v.title, "x": "x", "unit": v.unit, "yLabel": v.unit, "series": [s.name for s in v.series], "data": [{"x": label, **{s.name: s.values[i] for s in v.series}} for i, label in enumerate(v.labels)]}


@router.post("/generate", status_code=201)
def generate(body: Generate, user: CurrentUser, db: DB) -> dict:
    _check_category(body.task, body.ielts_type, body.category)
    chart = body.task == 1 and body.ielts_type == "academic"
    if chart and body.category not in ("Line graph", "Bar chart", "Pie chart", "Table"):
        raise HTTPException(422, "AI can create line graphs, bar charts, pie charts and tables. Maps, processes and mixed charts are available in the bundled questions.")
    out: Any = ai.generate_writing(user.settings, body.task, body.ielts_type, body.category, body.topic.strip())
    visual = _visual(out) if chart else None
    if chart and visual is None:
        raise ai.AIError("The AI service returned inconsistent chart data. Please try again.")
    row = WritingQuestion(user_id=user.id, task=body.task, ielts_type="both" if body.task == 2 else body.ielts_type, category=body.category, title=out.title[:200], prompt=out.prompt, visual=visual, model_answer=out.model_answer,
                          vocabulary=[[v.phrase, v.meaning] for v in out.vocabulary], source="ai")
    db.add(row)
    db.flush()
    return question_view(row)


@router.delete("/questions/{question_id}")
def delete_question(question_id: int, user: CurrentUser, db: DB) -> dict:
    row = owned(db, WritingQuestion, question_id, user)
    if db.scalar(select(func.count()).select_from(WritingAnswer).where(WritingAnswer.question_id == row.id)):
        raise HTTPException(409, "This question has saved answers, so it cannot be deleted.")
    db.delete(row)
    return {"ok": True}


# ---------------------------------------------------------------- answers
class NewAnswer(Body):
    question_id: int
    fresh: bool = False


class Autosave(Body):
    text: str = Field(max_length=30000)
    time_spent_seconds: int = Field(ge=0, le=86400)
    revision: int = Field(ge=0, description="Revision the edit is based on")


class AssessBody(Body):
    method: Literal["auto", "ai", "local"] = "auto"


@router.post("/answers", status_code=201)
def open_answer(body: NewAnswer, user: CurrentUser, db: DB) -> dict:
    """Continues the existing draft of this question, or starts a new one."""
    question_row = load_question(db, user, body.question_id)
    row = None if body.fresh else db.scalar(select(WritingAnswer).where(WritingAnswer.user_id == user.id, WritingAnswer.question_id == question_row.id, WritingAnswer.status == "draft", WritingAnswer.mock_id.is_(None),
                                                                       WritingAnswer.deleted_at.is_(None)).order_by(WritingAnswer.id.desc()).limit(1))
    if row is None:
        row = WritingAnswer(user_id=user.id, question_id=question_row.id)
        db.add(row)
        db.flush()
        db.refresh(row)
    return answer_view(row)


@router.get("/answers")
def list_answers(user: CurrentUser, db: DB, task: int | None = None, status: Literal["draft", "assessed"] | None = None, q: str = "", offset: Annotated[int, Query(ge=0)] = 0, limit: Annotated[int, Query(ge=1, le=100)] = 20) -> dict:
    query = select(WritingAnswer).join(WritingQuestion).where(WritingAnswer.user_id == user.id, WritingAnswer.deleted_at.is_(None), WritingAnswer.word_count > 0)
    if task:
        query = query.where(WritingQuestion.task == task)
    if status:
        query = query.where(WritingAnswer.status == status)
    if q.strip():
        query = query.where(or_(WritingQuestion.title.icontains(q.strip(), autoescape=True), WritingAnswer.text.icontains(q.strip(), autoescape=True)))
    total = db.scalar(select(func.count()).select_from(query.subquery()))
    rows = db.scalars(query.options(selectinload(WritingAnswer.question), selectinload(WritingAnswer.assessments)).order_by(WritingAnswer.updated_at.desc()).offset(offset).limit(limit)).all()
    return {"total": total, "items": [answer_view(a, full=False) for a in rows]}


@router.get("/answers/{answer_id}")
def read_answer(answer_id: int, user: CurrentUser, db: DB) -> dict:
    return answer_view(owned(db, WritingAnswer, answer_id, user))


def autosave_answer(row: WritingAnswer, body: Autosave) -> dict:
    if body.revision < row.revision:
        raise HTTPException(409, "This answer was changed in another window. Reload the page to see the newest version.")
    row.text, row.word_count = body.text, count_words(body.text)
    row.time_spent_seconds = max(row.time_spent_seconds, body.time_spent_seconds)
    row.revision += 1
    row.updated_at = utcnow()
    return {"revision": row.revision, "word_count": row.word_count, "updated_at": row.updated_at}


@router.patch("/answers/{answer_id}")
def autosave(answer_id: int, body: Autosave, user: CurrentUser, db: DB) -> dict:
    row = owned(db, WritingAnswer, answer_id, user, lock=True)
    if row.status != "draft":
        raise HTTPException(409, "This answer has already been submitted. Start a new version to continue writing.")
    if mocks.writing_closed(db, row):
        raise HTTPException(409, "The time for this exam section is over.")
    return autosave_answer(row, body)


@router.post("/answers/{answer_id}/submit")
def submit(answer_id: int, body: AssessBody, user: CurrentUser, db: DB) -> dict:
    """Submits and assesses. Submitting again (for example with AI) adds a new assessment to the same answer."""
    row = owned(db, WritingAnswer, answer_id, user)
    if row.word_count < 20:
        raise HTTPException(422, "Write at least 20 words before you submit.")
    row.submitted_at = row.submitted_at or utcnow()
    if row.status == "draft":
        row.status = "submitted"
    db.commit()  # the submission is safe even if the assessment fails
    assessments.assess_writing_answer(db, user.settings, row, body.method)
    db.expire(row, ["assessments"])
    return answer_view(row)


@router.post("/answers/{answer_id}/revise", status_code=201)
def revise(answer_id: int, user: CurrentUser, db: DB) -> dict:
    """A new draft that starts with the submitted text; the original stays in the history."""
    old = owned(db, WritingAnswer, answer_id, user)
    row = WritingAnswer(user_id=user.id, question_id=old.question_id, text=old.text, word_count=old.word_count)
    db.add(row)
    db.flush()
    db.refresh(row)
    return answer_view(row)


@router.get("/answers/{answer_id}/assessments")
def assessment_history(answer_id: int, user: CurrentUser, db: DB) -> list[dict]:
    return [assessment_view(a) for a in owned(db, WritingAnswer, answer_id, user).assessments]


@router.delete("/answers/{answer_id}")
def delete_answer(answer_id: int, user: CurrentUser, db: DB) -> dict:
    row = owned(db, WritingAnswer, answer_id, user)
    row.deleted_at = utcnow()
    performance.forget(db, user.id, "writing_answer", row.id)
    return {"ok": True, "recycle_bin": True}
