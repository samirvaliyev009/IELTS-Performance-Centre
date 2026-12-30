from __future__ import annotations

import base64
import os
import re
import secrets
from typing import Annotated, Any, Literal

from fastapi import APIRouter, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.responses import FileResponse
from pydantic import Field
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, selectinload

from ..config import RECORDINGS_DIR
from ..content.pronunciation import LAB
from ..deps import DB, Body, CurrentUser, owned, pick
from ..models import SpeakingAnswer, SpeakingAssessment, SpeakingQuestion, SpeakingRecording, User, utcnow
from ..services import ai, assessments, performance, transcription
from ..services.local_analysis import count_words, speech_statistics

router = APIRouter(prefix="/api/speaking", tags=["speaking"])
MAX_AUDIO = 60 * 1024 * 1024
EXTENSIONS = {"audio/webm": "webm", "audio/ogg": "ogg", "audio/mp4": "m4a", "audio/mpeg": "mp3", "audio/wav": "wav"}


def visible(user: User):
    return or_(SpeakingQuestion.user_id.is_(None), SpeakingQuestion.user_id == user.id)


def question_view(q: SpeakingQuestion) -> dict:
    return pick(q, "id", "part", "topic", "question", "bullets", "vocabulary", "parent_id", "source")


def recording_view(r: SpeakingRecording) -> dict:
    return pick(r, "id", "answer_id", "label", "mime_type", "size_bytes", "duration_seconds", "audio_metrics", "transcript", "transcript_source", "status", "created_at")


def assessment_view(a: SpeakingAssessment) -> dict:
    return pick(a, "id", "method", "fluency_coherence", "lexical_resource", "grammatical_range", "pronunciation", "overall", "details", "created_at")


def answer_view(a: SpeakingAnswer, full: bool = True) -> dict:
    recordings = [r for r in a.recordings if r.deleted_at is None]
    latest = a.assessments[-1] if a.assessments else None
    data = {**pick(a, "id", "transcript", "input_mode", "status", "mock_id", "created_at", "updated_at"), "question": question_view(a.question), "words": count_words(a.transcript),
            "recordings": [recording_view(r) for r in recordings], "overall": latest.overall if latest else None, "method": latest.method if latest else None}
    if full:
        data["assessment"] = assessment_view(latest) if latest else None
        data["assessment_count"] = len(a.assessments)
        last = next((r for r in reversed(recordings) if r.status == "saved"), None)
        data["statistics"] = speech_statistics(a.transcript, last.duration_seconds, last.audio_metrics) if last and a.input_mode == "recorded" else None
    return data


def load_question(db: Session, user: User, question_id: int) -> SpeakingQuestion:
    row = db.scalar(select(SpeakingQuestion).where(SpeakingQuestion.id == question_id, visible(user)))
    if row is None:
        raise HTTPException(404, "This question does not exist.")
    return row


# -------------------------------------------------------------- questions
@router.get("/topics")
def topics(user: CurrentUser, db: DB) -> list[dict]:
    answered = select(SpeakingAnswer.question_id).where(SpeakingAnswer.user_id == user.id, SpeakingAnswer.deleted_at.is_(None), SpeakingAnswer.status == "assessed").distinct().subquery()
    rows = db.execute(select(SpeakingQuestion.topic, func.count(SpeakingQuestion.id), func.count(answered.c.question_id)).outerjoin(answered, answered.c.question_id == SpeakingQuestion.id)
                      .where(SpeakingQuestion.part == 1, visible(user)).group_by(SpeakingQuestion.topic).order_by(func.min(SpeakingQuestion.id))).all()
    return [{"topic": t, "questions": n, "answered": a} for t, n, a in rows]


@router.get("/questions")
def questions(user: CurrentUser, db: DB, part: Annotated[int, Query(ge=1, le=3)], topic: str | None = None, parent_id: int | None = None) -> list[dict]:
    query = select(SpeakingQuestion).where(SpeakingQuestion.part == part, visible(user)).order_by(SpeakingQuestion.id)
    if topic:
        query = query.where(SpeakingQuestion.topic == topic)
    if parent_id:
        query = query.where(SpeakingQuestion.parent_id == parent_id)
    items = db.scalars(query).all()
    best = dict(db.execute(select(SpeakingAnswer.question_id, func.max(SpeakingAssessment.overall)).join(SpeakingAssessment, SpeakingAssessment.answer_id == SpeakingAnswer.id)
                           .where(SpeakingAnswer.user_id == user.id, SpeakingAnswer.deleted_at.is_(None)).group_by(SpeakingAnswer.question_id)).all())
    return [{**question_view(q), "best_band": best.get(q.id), "answered": q.id in best} for q in items]


@router.get("/questions/{question_id}")
def question(question_id: int, user: CurrentUser, db: DB) -> dict:
    return question_view(load_question(db, user, question_id))


@router.get("/questions/{question_id}/model")
def model_answer(question_id: int, user: CurrentUser, db: DB) -> dict:
    row = load_question(db, user, question_id)
    return {"model_answer": row.model_answer, "words": count_words(row.model_answer)}


@router.delete("/questions/{question_id}")
def delete_question(question_id: int, user: CurrentUser, db: DB) -> dict:
    """Only the learner's own generated questions without answers can be removed."""
    row = owned(db, SpeakingQuestion, question_id, user)
    family = [row.id, *db.scalars(select(SpeakingQuestion.id).where(SpeakingQuestion.parent_id == row.id))]
    if db.scalar(select(func.count()).select_from(SpeakingAnswer).where(SpeakingAnswer.question_id.in_(family))):
        raise HTTPException(409, "This question has saved answers, so it cannot be deleted.")
    db.delete(row)
    return {"ok": True}


class Generate(Body):
    part: Literal[1, 2, 3]
    topic: str = Field("", max_length=120)


@router.post("/generate", status_code=201)
def generate(body: Generate, user: CurrentUser, db: DB) -> list[dict]:
    out: Any = ai.generate_speaking(user.settings, body.part, body.topic.strip())
    created = []

    def add(**values) -> SpeakingQuestion:
        row = SpeakingQuestion(user_id=user.id, source="ai", **values)
        db.add(row)
        db.flush()
        created.append(row)
        return row

    if body.part == 2:
        if len(out.bullets) < 3 or not out.part3:
            raise ai.AIError("The AI service returned an incomplete cue card. Please try again.")
        card = add(part=2, topic=out.topic[:120], question=out.question, bullets=out.bullets[:4], model_answer=out.model_answer, vocabulary=[[v.phrase, v.meaning] for v in out.vocabulary])
        for item in out.part3[:6]:
            add(part=3, topic=out.topic[:120], question=item.question, model_answer=item.model_answer, parent_id=card.id)
    else:
        for item in out.questions[:8]:
            add(part=body.part, topic=(body.topic.strip() or "My generated questions")[:120], question=item.question, model_answer=item.model_answer)
    return [question_view(q) for q in created]


# ---------------------------------------------------------------- answers
class NewAnswer(Body):
    question_id: int
    transcript: str = Field("", max_length=20000)
    input_mode: Literal["typed", "recorded"] = "typed"


class AnswerPatch(Body):
    transcript: str | None = Field(None, max_length=20000)
    input_mode: Literal["typed", "recorded"] | None = None


class AssessBody(Body):
    method: Literal["auto", "ai", "local"] = "auto"


@router.post("/answers", status_code=201)
def create_answer(body: NewAnswer, user: CurrentUser, db: DB) -> dict:
    row = SpeakingAnswer(user_id=user.id, question_id=load_question(db, user, body.question_id).id, transcript=body.transcript, input_mode=body.input_mode)
    db.add(row)
    db.flush()
    db.refresh(row)
    return answer_view(row)


@router.get("/answers")
def list_answers(user: CurrentUser, db: DB, part: int | None = None, q: str = "", offset: Annotated[int, Query(ge=0)] = 0, limit: Annotated[int, Query(ge=1, le=100)] = 20) -> dict:
    query = select(SpeakingAnswer).join(SpeakingQuestion).where(SpeakingAnswer.user_id == user.id, SpeakingAnswer.deleted_at.is_(None), or_(SpeakingAnswer.transcript != "", SpeakingAnswer.recordings.any()))
    if part:
        query = query.where(SpeakingQuestion.part == part)
    if q.strip():
        query = query.where(or_(SpeakingQuestion.question.icontains(q.strip(), autoescape=True), SpeakingAnswer.transcript.icontains(q.strip(), autoescape=True)))
    total = db.scalar(select(func.count()).select_from(query.subquery()))
    rows = db.scalars(query.options(selectinload(SpeakingAnswer.question), selectinload(SpeakingAnswer.recordings), selectinload(SpeakingAnswer.assessments)).order_by(SpeakingAnswer.id.desc()).offset(offset).limit(limit)).all()
    return {"total": total, "items": [answer_view(a, full=False) for a in rows]}


@router.get("/drafts/{question_id}")
def draft(question_id: int, user: CurrentUser, db: DB) -> dict | None:
    """The newest unfinished answer to a question, so work continues after a restart."""
    row = db.scalar(select(SpeakingAnswer).where(SpeakingAnswer.user_id == user.id, SpeakingAnswer.question_id == question_id, SpeakingAnswer.mock_id.is_(None), SpeakingAnswer.deleted_at.is_(None), SpeakingAnswer.status == "draft",
                                                 or_(SpeakingAnswer.transcript != "", SpeakingAnswer.recordings.any(SpeakingRecording.deleted_at.is_(None)))).order_by(SpeakingAnswer.id.desc()).limit(1))
    return answer_view(row) if row else None


@router.get("/answers/{answer_id}")
def read_answer(answer_id: int, user: CurrentUser, db: DB) -> dict:
    return answer_view(owned(db, SpeakingAnswer, answer_id, user))


@router.patch("/answers/{answer_id}")
def patch_answer(answer_id: int, body: AnswerPatch, user: CurrentUser, db: DB) -> dict:
    row = owned(db, SpeakingAnswer, answer_id, user)
    for name, value in body.model_dump(exclude_none=True).items():
        setattr(row, name, value)
    db.flush()
    return {"ok": True, "words": count_words(row.transcript), "updated_at": row.updated_at}


@router.post("/answers/{answer_id}/assess")
def assess(answer_id: int, body: AssessBody, user: CurrentUser, db: DB) -> dict:
    row = owned(db, SpeakingAnswer, answer_id, user)
    if count_words(row.transcript) < 3:
        raise HTTPException(422, "Type your answer or add a transcript of the recording first. The assessment is based on your words.")
    db.commit()  # nothing the learner wrote depends on the outcome of the assessment
    assessments.assess_speaking_answer(db, user.settings, row, body.method)
    db.expire(row, ["assessments"])
    return answer_view(row)


@router.get("/answers/{answer_id}/assessments")
def assessment_history(answer_id: int, user: CurrentUser, db: DB) -> list[dict]:
    return [assessment_view(a) for a in owned(db, SpeakingAnswer, answer_id, user).assessments]


@router.delete("/answers/{answer_id}")
def delete_answer(answer_id: int, user: CurrentUser, db: DB) -> dict:
    row = owned(db, SpeakingAnswer, answer_id, user)
    row.deleted_at = utcnow()
    performance.forget(db, user.id, "speaking_answer", row.id)
    return {"ok": True, "recycle_bin": True}


# ------------------------------------------------------------- recordings
class NewRecording(Body):
    answer_id: int | None = None
    mime_type: str = Field(max_length=80)
    label: str = Field("", max_length=200)


def _path(recording: SpeakingRecording):
    return RECORDINGS_DIR / recording.file_name


@router.post("/recordings", status_code=201)
def start_recording(body: NewRecording, user: CurrentUser, db: DB) -> dict:
    extension = EXTENSIONS.get(body.mime_type.split(";")[0].strip().lower())
    if not extension:
        raise HTTPException(415, "This audio format is not supported.")
    if body.answer_id is not None:
        owned(db, SpeakingAnswer, body.answer_id, user)
    row = SpeakingRecording(user_id=user.id, answer_id=body.answer_id, label=body.label.strip(), mime_type=body.mime_type, file_name=f"{utcnow():%Y%m%d-%H%M%S}-{secrets.token_hex(6)}.{extension}")
    db.add(row)
    db.flush()
    _path(row).touch()
    return recording_view(row)


async def _body(request: Request, limit: int) -> bytes:
    chunks, size = [], 0
    async for chunk in request.stream():
        size += len(chunk)
        if size > limit:
            raise HTTPException(413, "The recording is too large.")
        chunks.append(chunk)
    return b"".join(chunks)


@router.put("/recordings/{recording_id}/chunk")
async def append_chunk(recording_id: int, request: Request, user: CurrentUser, db: DB, offset: Annotated[int, Query(ge=0)], seconds: Annotated[float, Query(ge=0, le=7200)] = 0) -> dict:
    """Audio is written to disk while the learner speaks, so a crash loses at most a few seconds."""
    data = await _body(request, 8 * 1024 * 1024)
    row = owned(db, SpeakingRecording, recording_id, user, lock=True)
    if row.status != "partial":
        raise HTTPException(409, "This recording is already finished.")
    path = _path(row)
    current = path.stat().st_size if path.exists() else 0
    if offset > current:
        raise HTTPException(409, f"Expected offset {current}.")
    if offset + len(data) > MAX_AUDIO:
        raise HTTPException(413, "The recording is too large.")
    with path.open("r+b" if path.exists() else "wb") as handle:
        handle.seek(offset)  # repeating a chunk after a network error is harmless
        handle.write(data)
        handle.truncate()
        handle.flush()
        os.fsync(handle.fileno())
    row.size_bytes, row.duration_seconds = offset + len(data), seconds
    return {"size": row.size_bytes}


METRICS = ("pause_count", "long_pause_count", "longest_pause", "mean_pause", "silence_ratio", "speaking_seconds")


def _metrics(raw: str) -> dict:
    import json
    try:
        data = json.loads(raw or "{}")
    except ValueError:
        raise HTTPException(422, "The audio measurements are not valid.") from None
    clean = {k: round(float(data[k]), 3) for k in METRICS if isinstance(data.get(k), (int, float)) and 0 <= data[k] < 100000} if isinstance(data, dict) else {}
    if "silence_ratio" in clean and clean["silence_ratio"] > 1:
        clean = {}
    return clean


@router.post("/recordings/{recording_id}/finish")
def finish_recording(recording_id: int, user: CurrentUser, db: DB, duration: Annotated[float, Form(ge=0, le=7200)], metrics: Annotated[str, Form(max_length=2000)] = "{}", file: Annotated[UploadFile | None, File()] = None) -> dict:
    row = owned(db, SpeakingRecording, recording_id, user, lock=True)
    path = _path(row)
    if file is not None:
        temporary = path.with_suffix(path.suffix + ".new")
        size = 0
        with temporary.open("wb") as out:
            while chunk := file.file.read(1024 * 1024):
                size += len(chunk)
                if size > MAX_AUDIO:
                    out.close()
                    temporary.unlink()
                    raise HTTPException(413, "The recording is too large.")
                out.write(chunk)
        if size:
            os.replace(temporary, path)
        else:
            temporary.unlink()
    row.size_bytes = path.stat().st_size if path.exists() else 0
    if not row.size_bytes:
        raise HTTPException(422, "The recording is empty. Check your microphone and try again.")
    row.duration_seconds, row.audio_metrics, row.status = duration or row.duration_seconds, _metrics(metrics), "saved"
    if row.answer_id:
        owned(db, SpeakingAnswer, row.answer_id, user).input_mode = "recorded"
    db.flush()
    return recording_view(row)


@router.get("/recordings/recoverable")
def recoverable(user: CurrentUser, db: DB) -> list[dict]:
    """Recordings interrupted by a crash or a closed window that already contain audio."""
    rows = db.scalars(select(SpeakingRecording).where(SpeakingRecording.user_id == user.id, SpeakingRecording.status == "partial", SpeakingRecording.deleted_at.is_(None), SpeakingRecording.size_bytes > 0).order_by(SpeakingRecording.id.desc())).all()
    result = []
    for row in rows:
        question_text = db.scalar(select(SpeakingQuestion.question).join(SpeakingAnswer).where(SpeakingAnswer.id == row.answer_id)) if row.answer_id else row.label
        result.append({**recording_view(row), "question": question_text})
    return result


@router.get("/recordings")
def list_recordings(user: CurrentUser, db: DB, lab: bool = False) -> list[dict]:
    query = select(SpeakingRecording).where(SpeakingRecording.user_id == user.id, SpeakingRecording.deleted_at.is_(None), SpeakingRecording.status == "saved")
    query = query.where(SpeakingRecording.answer_id.is_(None) if lab else SpeakingRecording.answer_id.is_not(None))
    return [recording_view(r) for r in db.scalars(query.order_by(SpeakingRecording.id.desc()).limit(50))]


@router.get("/recordings/{recording_id}/audio")
def audio(recording_id: int, user: CurrentUser, db: DB) -> FileResponse:
    row = owned(db, SpeakingRecording, recording_id, user)
    if not _path(row).exists():
        raise HTTPException(404, "The audio file is missing from the data folder.")
    return FileResponse(_path(row), media_type=row.mime_type.split(";")[0], headers={"Cache-Control": "private, no-cache"})


class RecordingPatch(Body):
    transcript: str | None = Field(None, max_length=20000)
    transcript_source: Literal["browser", "whisper", "service", "manual", "edited"] | None = None
    label: str | None = Field(None, max_length=200)


@router.patch("/recordings/{recording_id}")
def patch_recording(recording_id: int, body: RecordingPatch, user: CurrentUser, db: DB) -> dict:
    row = owned(db, SpeakingRecording, recording_id, user)
    for name, value in body.model_dump(exclude_none=True).items():
        setattr(row, name, value)
    return recording_view(row)


@router.delete("/recordings/{recording_id}")
def delete_recording(recording_id: int, user: CurrentUser, db: DB) -> dict:
    owned(db, SpeakingRecording, recording_id, user).deleted_at = utcnow()
    return {"ok": True, "recycle_bin": True}


@router.post("/recordings/{recording_id}/transcribe")
def transcribe(recording_id: int, user: CurrentUser, db: DB) -> dict:
    row = owned(db, SpeakingRecording, recording_id, user)
    text, source = transcription.transcribe(user.settings, _path(row), row.mime_type)
    if not text:
        raise HTTPException(422, "No speech was recognised in this recording.")
    row.transcript, row.transcript_source = text, source
    if row.answer_id:
        answer = owned(db, SpeakingAnswer, row.answer_id, user)
        if not answer.transcript.strip():
            answer.transcript = text
    return recording_view(row)


@router.post("/answers/{answer_id}/pronunciation")
def pronunciation(answer_id: int, user: CurrentUser, db: DB, wav: Annotated[UploadFile, File()]) -> dict:
    """The browser converts the recording to 16 kHz WAV; the audio itself is analysed by the configured speech model."""
    answer = owned(db, SpeakingAnswer, answer_id, user)
    if not answer.assessments:
        raise HTTPException(409, "Assess the answer first; the pronunciation result is added to that assessment.")
    data = wav.file.read(25 * 1024 * 1024 + 1)
    if len(data) > 25 * 1024 * 1024 or not re.match(rb"RIFF....WAVE", data[:12], re.S):
        raise HTTPException(422, "The audio could not be prepared for analysis.")
    result = ai.assess_pronunciation(user.settings, base64.b64encode(data).decode(), answer.transcript)
    latest = answer.assessments[-1]
    criteria = {**latest.details["criteria"], "pronunciation": {"band": result["band"], "reason": result["reason"], "improve": result["improve"], "evidence": []}}
    overall = ai.mean_criteria([c["band"] for c in criteria.values()])
    latest.details = {**latest.details, "criteria": criteria, "overall": overall, "pronunciation_audio": result, "not_assessed": [n for n in latest.details["not_assessed"] if n["criterion"] != "pronunciation"],
                      "overall_note": "Average of all assessed criteria, including pronunciation analysed from your audio. This is a practice estimate."}
    latest.pronunciation, latest.overall = result["band"], overall
    db.flush()
    performance.record(db, user.id, "speaking", "speaking_answer", answer.id, band=overall, method=latest.method, weight=1.0 if latest.method == "ai" else 0.6,
                       details=assessments.speaking_details(answer.question.part, latest.details))
    return answer_view(answer)


@router.get("/pronunciation-lab")
def pronunciation_lab(user: CurrentUser) -> dict:
    return LAB
