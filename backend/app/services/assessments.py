"""Runs an assessment (AI when configured, otherwise offline) and stores every part of it."""
from __future__ import annotations

from sqlalchemy.orm import Session

from ..models import AIAssessment, SpeakingAnswer, SpeakingAssessment, UserSettings, WritingAnswer, WritingAssessment
from . import ai, error_log, local_analysis, performance

SPEAKING = ("fluency_coherence", "lexical_resource", "grammatical_range", "pronunciation")
WRITING = ("task_achievement", "coherence_cohesion", "lexical_resource", "grammatical_range")


def _use_ai(settings: UserSettings, method: str) -> bool:
    """method: auto (AI if configured), ai (fail when unavailable) or local."""
    return method == "ai" or (method == "auto" and ai.configured(settings))


def _run(settings: UserSettings, method: str, local: dict, assess) -> dict:
    if not _use_ai(settings, method):
        return local
    try:
        return assess()
    except ai.AIError as exc:
        if method == "ai":
            raise
        return {**local, "notice": f"{exc} This offline estimate is shown instead; you can request AI feedback again."}


def store_audit(db: Session, user_id: int, skill: str, source_id: int, original: str, result: dict) -> AIAssessment:
    row = AIAssessment(
        user_id=user_id, skill=skill, source_id=source_id, original_answer=original, corrected_answer=result["corrected_text"],
        criterion_scores={k: c["band"] for k, c in result["criteria"].items()}, estimated_band=result["overall"], feedback=result, recommendations=result["recommendations"],
        provider=result.get("provider", "local"), model=result.get("model", "local-rules"), assessment_version=result["version"])
    db.add(row)
    db.flush()
    return row


def speaking_items(answers: list[SpeakingAnswer]) -> list[dict]:
    items = []
    for answer in answers:
        takes = [r for r in answer.recordings if r.deleted_at is None and r.status == "saved"]
        take = takes[-1] if takes and answer.input_mode == "recorded" else None
        items.append({"part": answer.question.part, "question": " ".join([answer.question.question, *answer.question.bullets]), "transcript": answer.transcript,
                      "duration": take.duration_seconds if take else 0, "metrics": take.audio_metrics if take else None})
    return items


def run_speaking(settings: UserSettings, answers: list[SpeakingAnswer], method: str) -> dict:
    items = speaking_items(answers)
    local = local_analysis.assess_speaking(items)
    return _run(settings, method, local, lambda: ai.assess_speaking(settings, items, local))


def assess_speaking_answer(db: Session, settings: UserSettings, answer: SpeakingAnswer, method: str) -> SpeakingAssessment:
    result = run_speaking(settings, [answer], method)
    audit = store_audit(db, answer.user_id, "speaking", answer.id, answer.transcript, result)
    row = SpeakingAssessment(user_id=answer.user_id, answer_id=answer.id, ai_assessment_id=audit.id, method=result["method"], overall=result["overall"], details=result,
                             **{k: result["criteria"][k]["band"] for k in SPEAKING})
    db.add(row)
    db.flush()
    answer.status = "assessed"
    error_log.log_errors(db, answer.user_id, result["errors"], "speaking", answer.id)
    performance.record(db, answer.user_id, "speaking", "speaking_answer", answer.id, band=result["overall"], method=result["method"],
                       weight=(1.0 if result["method"] == "ai" else 0.5) * {1: 0.6, 2: 1.0, 3: 0.8}[answer.question.part], details=speaking_details(answer.question.part, result))
    return row


def speaking_details(part: int | None, result: dict) -> dict:
    stats = result["statistics"]
    return {"part": part, "criteria": {k: c["band"] for k, c in result["criteria"].items()}, "words": stats.get("words"), "wpm": stats.get("words_per_minute"),
            "fillers": stats.get("filler_total"), "duration": stats.get("duration_seconds"), "long_pauses": stats.get("long_pause_count")}


def run_writing(settings: UserSettings, answer: WritingAnswer, method: str) -> dict:
    q = answer.question
    local = local_analysis.assess_writing(q.task, q.category, q.prompt, answer.text, q.ielts_type)
    return _run(settings, method, local, lambda: ai.assess_writing(settings, q.task, q.category, q.prompt, q.visual, answer.text, local))


def assess_writing_answer(db: Session, settings: UserSettings, answer: WritingAnswer, method: str) -> WritingAssessment:
    result = run_writing(settings, answer, method)
    audit = store_audit(db, answer.user_id, "writing", answer.id, answer.text, result)
    row = WritingAssessment(user_id=answer.user_id, answer_id=answer.id, ai_assessment_id=audit.id, method=result["method"], overall=result["overall"], details=result,
                            **{k: result["criteria"][k]["band"] for k in WRITING})
    db.add(row)
    db.flush()
    answer.status = "assessed"
    error_log.log_errors(db, answer.user_id, result["errors"], "writing", answer.id)
    if answer.mock_id is None:  # inside a mock exam the combined band is recorded once, by the exam
        performance.record(db, answer.user_id, "writing", "writing_answer", answer.id, band=result["overall"], method=result["method"],
                           weight=(1.0 if result["method"] == "ai" else 0.5) * (0.6 if answer.question.task == 1 else 1.0),
                           details={"task": answer.question.task, "category": answer.question.category, "words": answer.word_count, "criteria": {k: result["criteria"][k]["band"] for k in WRITING}})
    return row
