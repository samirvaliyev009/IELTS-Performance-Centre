"""Relational schema. All timestamps are timezone-aware UTC."""
from __future__ import annotations

from datetime import date, datetime, time, timezone
from typing import Any

from sqlalchemy import (
    Boolean, CheckConstraint, Date, DateTime, Float, ForeignKey, Index, Integer, String, Text, Time, UniqueConstraint,
    func, text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def band_check(*columns: str) -> tuple[CheckConstraint, ...]:
    return tuple(
        CheckConstraint(f"{c} IS NULL OR ({c} >= 0 AND {c} <= 9)", name=f"band_{c}") for c in columns
    )


class Timestamped:
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, server_default=func.now())


class SoftDelete:
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


def user_fk(index: bool = True) -> Mapped[int]:
    return mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=index)


# ------------------------------------------------------------------ users
class User(Timestamped, Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(64), unique=True)
    display_name: Mapped[str] = mapped_column(String(120))
    password_hash: Mapped[str] = mapped_column(Text)
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    settings: Mapped["UserSettings"] = relationship(back_populates="user", uselist=False, cascade="all, delete-orphan")


class AuthSession(Timestamped, Base):
    __tablename__ = "auth_sessions"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = user_fk()
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class UserSettings(Base):
    __tablename__ = "user_settings"
    __table_args__ = (
        CheckConstraint("ielts_type IN ('academic','general')", name="ielts_type"),
        CheckConstraint("theme IN ('light','dark','system')", name="theme"),
        CheckConstraint("explanation_language IN ('en','az','both')", name="explanation_language"),
        CheckConstraint("daily_study_minutes BETWEEN 5 AND 960", name="daily_minutes"),
        *band_check("target_overall", "target_speaking", "target_writing", "target_listening", "target_reading"),
    )
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    ielts_type: Mapped[str] = mapped_column(String(10), default="academic")
    target_overall: Mapped[float] = mapped_column(Float, default=7.5)
    target_speaking: Mapped[float] = mapped_column(Float, default=7.5)
    target_writing: Mapped[float] = mapped_column(Float, default=7.0)
    target_listening: Mapped[float] = mapped_column(Float, default=7.5)
    target_reading: Mapped[float] = mapped_column(Float, default=7.5)
    exam_date: Mapped[date | None] = mapped_column(Date)
    daily_study_minutes: Mapped[int] = mapped_column(Integer, default=90)
    preferred_study_time: Mapped[time | None] = mapped_column(Time, default=time(19, 0))
    daily_new_words: Mapped[int] = mapped_column(Integer, default=10)
    daily_review_words: Mapped[int] = mapped_column(Integer, default=20)
    srs_intervals: Mapped[list[int]] = mapped_column(JSONB, default=lambda: [1, 3, 7, 14, 30, 60])
    srs_mastered_days: Mapped[int] = mapped_column(Integer, default=30)
    ai_provider: Mapped[str] = mapped_column(String(20), default="none")
    ai_base_url: Mapped[str] = mapped_column(String(300), default="")
    ai_model: Mapped[str] = mapped_column(String(120), default="")
    ai_api_key_encrypted: Mapped[str | None] = mapped_column(Text)
    transcription_provider: Mapped[str] = mapped_column(String(20), default="browser")
    transcription_base_url: Mapped[str] = mapped_column(String(300), default="")
    transcription_model: Mapped[str] = mapped_column(String(120), default="")
    transcription_api_key_encrypted: Mapped[str | None] = mapped_column(Text)
    # model that accepts audio input; empty = pronunciation is reported as "not assessed"
    pronunciation_model: Mapped[str] = mapped_column(String(120), default="")
    audio_settings: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        default=lambda: {"device_id": "", "noise_suppression": True, "echo_cancellation": True,
                         "auto_gain": True, "bitrate": 64000},
    )
    theme: Mapped[str] = mapped_column(String(10), default="light")
    explanation_language: Mapped[str] = mapped_column(String(5), default="en")
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)
    user: Mapped[User] = relationship(back_populates="settings")


class StudySession(Base):
    __tablename__ = "study_sessions"
    __table_args__ = (Index("ix_study_sessions_user_started", "user_id", "started_at"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = user_fk(index=False)
    skill: Mapped[str] = mapped_column(String(20))
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    ended_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    duration_seconds: Mapped[int] = mapped_column(Integer, default=0)


# --------------------------------------------------------------- speaking
class SpeakingQuestion(Timestamped, Base):
    __tablename__ = "speaking_questions"
    __table_args__ = (
        CheckConstraint("part IN (1,2,3)", name="part"),
        Index("ix_speaking_questions_part_topic", "part", "topic"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    key: Mapped[str | None] = mapped_column(String(80), unique=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    part: Mapped[int] = mapped_column(Integer)
    topic: Mapped[str] = mapped_column(String(120))
    question: Mapped[str] = mapped_column(Text)
    bullets: Mapped[list[str]] = mapped_column(JSONB, default=list)
    parent_id: Mapped[int | None] = mapped_column(ForeignKey("speaking_questions.id", ondelete="CASCADE"), index=True)
    model_answer: Mapped[str] = mapped_column(Text, default="")
    vocabulary: Mapped[list[Any]] = mapped_column(JSONB, default=list)
    source: Mapped[str] = mapped_column(String(10), default="bundled")


class SpeakingAnswer(Timestamped, SoftDelete, Base):
    __tablename__ = "speaking_answers"
    __table_args__ = (Index("ix_speaking_answers_user_created", "user_id", "created_at"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = user_fk(index=False)
    question_id: Mapped[int] = mapped_column(ForeignKey("speaking_questions.id", ondelete="CASCADE"), index=True)
    mock_id: Mapped[int | None] = mapped_column(ForeignKey("mock_examinations.id", ondelete="CASCADE"), index=True)
    transcript: Mapped[str] = mapped_column(Text, default="")
    input_mode: Mapped[str] = mapped_column(String(10), default="typed")
    status: Mapped[str] = mapped_column(String(12), default="draft")
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)
    question: Mapped[SpeakingQuestion] = relationship()
    recordings: Mapped[list["SpeakingRecording"]] = relationship(
        back_populates="answer", cascade="all, delete-orphan", order_by="SpeakingRecording.id")
    assessments: Mapped[list["SpeakingAssessment"]] = relationship(
        cascade="all, delete-orphan", order_by="SpeakingAssessment.id")


class SpeakingRecording(Timestamped, SoftDelete, Base):
    __tablename__ = "speaking_recordings"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = user_fk()
    answer_id: Mapped[int | None] = mapped_column(ForeignKey("speaking_answers.id", ondelete="CASCADE"), index=True)
    label: Mapped[str] = mapped_column(String(200), default="")
    file_name: Mapped[str] = mapped_column(String(200))
    mime_type: Mapped[str] = mapped_column(String(80))
    size_bytes: Mapped[int] = mapped_column(Integer, default=0)
    duration_seconds: Mapped[float] = mapped_column(Float, default=0)
    audio_metrics: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    transcript: Mapped[str] = mapped_column(Text, default="")
    transcript_source: Mapped[str] = mapped_column(String(20), default="")
    status: Mapped[str] = mapped_column(String(12), default="partial")
    answer: Mapped[SpeakingAnswer | None] = relationship(back_populates="recordings")


class SpeakingAssessment(Timestamped, Base):
    __tablename__ = "speaking_assessments"
    __table_args__ = band_check("fluency_coherence", "lexical_resource", "grammatical_range", "pronunciation", "overall")
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = user_fk()
    answer_id: Mapped[int] = mapped_column(ForeignKey("speaking_answers.id", ondelete="CASCADE"), index=True)
    ai_assessment_id: Mapped[int | None] = mapped_column(ForeignKey("ai_assessments.id", ondelete="SET NULL"))
    method: Mapped[str] = mapped_column(String(10))
    fluency_coherence: Mapped[float | None] = mapped_column(Float)
    lexical_resource: Mapped[float | None] = mapped_column(Float)
    grammatical_range: Mapped[float | None] = mapped_column(Float)
    pronunciation: Mapped[float | None] = mapped_column(Float)
    overall: Mapped[float | None] = mapped_column(Float)
    details: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)


# ---------------------------------------------------------------- writing
class WritingQuestion(Timestamped, Base):
    __tablename__ = "writing_questions"
    __table_args__ = (
        CheckConstraint("task IN (1,2)", name="task"),
        Index("ix_writing_questions_task_type", "task", "ielts_type", "category"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    key: Mapped[str | None] = mapped_column(String(80), unique=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    task: Mapped[int] = mapped_column(Integer)
    ielts_type: Mapped[str] = mapped_column(String(10))
    category: Mapped[str] = mapped_column(String(40))
    title: Mapped[str] = mapped_column(String(200))
    prompt: Mapped[str] = mapped_column(Text)
    visual: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    model_answer: Mapped[str] = mapped_column(Text, default="")
    vocabulary: Mapped[list[Any]] = mapped_column(JSONB, default=list)
    source: Mapped[str] = mapped_column(String(10), default="bundled")


class WritingAnswer(Timestamped, SoftDelete, Base):
    __tablename__ = "writing_answers"
    __table_args__ = (Index("ix_writing_answers_user_created", "user_id", "created_at"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = user_fk(index=False)
    question_id: Mapped[int] = mapped_column(ForeignKey("writing_questions.id", ondelete="CASCADE"), index=True)
    mock_id: Mapped[int | None] = mapped_column(ForeignKey("mock_examinations.id", ondelete="CASCADE"), index=True)
    text: Mapped[str] = mapped_column(Text, default="")
    word_count: Mapped[int] = mapped_column(Integer, default=0)
    time_spent_seconds: Mapped[int] = mapped_column(Integer, default=0)
    revision: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String(12), default="draft")
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)
    question: Mapped[WritingQuestion] = relationship()
    assessments: Mapped[list["WritingAssessment"]] = relationship(
        cascade="all, delete-orphan", order_by="WritingAssessment.id")


class WritingAssessment(Timestamped, Base):
    __tablename__ = "writing_assessments"
    __table_args__ = band_check("task_achievement", "coherence_cohesion", "lexical_resource", "grammatical_range", "overall")
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = user_fk()
    answer_id: Mapped[int] = mapped_column(ForeignKey("writing_answers.id", ondelete="CASCADE"), index=True)
    ai_assessment_id: Mapped[int | None] = mapped_column(ForeignKey("ai_assessments.id", ondelete="SET NULL"))
    method: Mapped[str] = mapped_column(String(10))
    task_achievement: Mapped[float | None] = mapped_column(Float)
    coherence_cohesion: Mapped[float | None] = mapped_column(Float)
    lexical_resource: Mapped[float | None] = mapped_column(Float)
    grammatical_range: Mapped[float | None] = mapped_column(Float)
    overall: Mapped[float | None] = mapped_column(Float)
    details: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)


# --------------------------------------------------- listening and reading
class TestMixin(Timestamped):
    id: Mapped[int] = mapped_column(primary_key=True)
    key: Mapped[str | None] = mapped_column(String(80), unique=True)
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text, default="")
    # sections: passages/transcripts plus their question groups (instructions, options, visuals)
    sections: Mapped[list[Any]] = mapped_column(JSONB)
    total_questions: Mapped[int] = mapped_column(Integer, default=40)
    source: Mapped[str] = mapped_column(String(10), default="bundled")


class QuestionMixin:
    id: Mapped[int] = mapped_column(primary_key=True)
    section: Mapped[int] = mapped_column(Integer)
    number: Mapped[int] = mapped_column(Integer)
    group_key: Mapped[str] = mapped_column(String(40))
    question_type: Mapped[str] = mapped_column(String(40))
    prompt: Mapped[str] = mapped_column(Text, default="")
    options: Mapped[list[Any]] = mapped_column(JSONB, default=list)
    answers: Mapped[list[str]] = mapped_column(JSONB)
    explanation: Mapped[str] = mapped_column(Text, default="")


class ListeningTest(TestMixin, Base):
    __tablename__ = "listening_tests"
    questions: Mapped[list["ListeningQuestion"]] = relationship(
        cascade="all, delete-orphan", order_by="ListeningQuestion.number")


class ListeningQuestion(QuestionMixin, Base):
    __tablename__ = "listening_questions"
    __table_args__ = (UniqueConstraint("test_id", "number"),)
    test_id: Mapped[int] = mapped_column(ForeignKey("listening_tests.id", ondelete="CASCADE"))


class ReadingTest(TestMixin, Base):
    __tablename__ = "reading_tests"
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    ielts_type: Mapped[str] = mapped_column(String(10), default="academic")
    questions: Mapped[list["ReadingQuestion"]] = relationship(
        cascade="all, delete-orphan", order_by="ReadingQuestion.number")


class ReadingQuestion(QuestionMixin, Base):
    __tablename__ = "reading_questions"
    __table_args__ = (UniqueConstraint("test_id", "number"),)
    test_id: Mapped[int] = mapped_column(ForeignKey("reading_tests.id", ondelete="CASCADE"))


class TestAttempt(SoftDelete, Base):
    """One sitting of a listening or reading test. Draft answers are autosaved in `draft`."""
    __tablename__ = "test_attempts"
    __table_args__ = (
        CheckConstraint("(listening_test_id IS NULL) <> (reading_test_id IS NULL)", name="one_test"),
        CheckConstraint("mode IN ('practice','exam')", name="mode"),
        Index("ix_test_attempts_user_started", "user_id", "started_at"),
        *band_check("band"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = user_fk(index=False)
    skill: Mapped[str] = mapped_column(String(10))
    listening_test_id: Mapped[int | None] = mapped_column(ForeignKey("listening_tests.id", ondelete="CASCADE"), index=True)
    reading_test_id: Mapped[int | None] = mapped_column(ForeignKey("reading_tests.id", ondelete="CASCADE"), index=True)
    mock_id: Mapped[int | None] = mapped_column(ForeignKey("mock_examinations.id", ondelete="CASCADE"), index=True)
    section: Mapped[int | None] = mapped_column(Integer)  # NULL = whole test
    mode: Mapped[str] = mapped_column(String(10))
    status: Mapped[str] = mapped_column(String(12), default="in_progress")
    draft: Mapped[dict[str, str]] = mapped_column(JSONB, default=dict)
    flags: Mapped[list[int]] = mapped_column(JSONB, default=list)
    playback: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    deadline: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    time_spent_seconds: Mapped[int] = mapped_column(Integer, default=0)
    raw_score: Mapped[int | None] = mapped_column(Integer)
    total: Mapped[int | None] = mapped_column(Integer)
    band: Mapped[float | None] = mapped_column(Float)
    auto_submitted: Mapped[bool] = mapped_column(Boolean, default=False)


class AnswerMixin:
    id: Mapped[int] = mapped_column(primary_key=True)
    answer: Mapped[str] = mapped_column(Text, default="")
    is_correct: Mapped[bool] = mapped_column(Boolean)
    answered_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ListeningAnswer(AnswerMixin, Base):
    __tablename__ = "listening_answers"
    __table_args__ = (UniqueConstraint("attempt_id", "question_id"),)
    user_id: Mapped[int] = user_fk()
    attempt_id: Mapped[int] = mapped_column(ForeignKey("test_attempts.id", ondelete="CASCADE"))
    question_id: Mapped[int] = mapped_column(ForeignKey("listening_questions.id", ondelete="CASCADE"), index=True)


class ReadingAnswer(AnswerMixin, Base):
    __tablename__ = "reading_answers"
    __table_args__ = (UniqueConstraint("attempt_id", "question_id"),)
    user_id: Mapped[int] = user_fk()
    attempt_id: Mapped[int] = mapped_column(ForeignKey("test_attempts.id", ondelete="CASCADE"))
    question_id: Mapped[int] = mapped_column(ForeignKey("reading_questions.id", ondelete="CASCADE"), index=True)


class SavedPassage(Timestamped, Base):
    """Highlights and saved extracts from reading passages."""
    __tablename__ = "saved_passages"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = user_fk()
    reading_test_id: Mapped[int] = mapped_column(ForeignKey("reading_tests.id", ondelete="CASCADE"), index=True)
    section: Mapped[int] = mapped_column(Integer)
    paragraph: Mapped[int] = mapped_column(Integer)
    start: Mapped[int] = mapped_column(Integer)
    end: Mapped[int] = mapped_column(Integer)
    text: Mapped[str] = mapped_column(Text)
    note: Mapped[str] = mapped_column(Text, default="")
    kind: Mapped[str] = mapped_column(String(10), default="highlight")


# ------------------------------------------------------------- vocabulary
class Vocabulary(SoftDelete, Base):
    __tablename__ = "vocabulary"
    __table_args__ = (
        Index("uq_vocabulary_user_word", "user_id", text("lower(word)"), "part_of_speech",
              unique=True, postgresql_where=text("deleted_at IS NULL")),
        Index("ix_vocabulary_user_due", "user_id", "due_at"),
        CheckConstraint("status IN ('new','learning','reviewing','mastered')", name="status"),
        CheckConstraint("cefr IN ('','A1','A2','B1','B2','C1','C2')", name="cefr"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = user_fk(index=False)
    word: Mapped[str] = mapped_column(String(160))
    ipa: Mapped[str] = mapped_column(String(160), default="")
    cefr: Mapped[str] = mapped_column(String(2), default="")
    part_of_speech: Mapped[str] = mapped_column(String(40), default="")
    definition: Mapped[str] = mapped_column(Text, default="")
    translation_az: Mapped[str] = mapped_column(Text, default="")
    synonyms: Mapped[list[str]] = mapped_column(JSONB, default=list)
    antonyms: Mapped[list[str]] = mapped_column(JSONB, default=list)
    collocations: Mapped[list[str]] = mapped_column(JSONB, default=list)
    examples: Mapped[list[str]] = mapped_column(JSONB, default=list)
    topic: Mapped[str] = mapped_column(String(80), default="General")
    ielts_focus: Mapped[bool] = mapped_column(Boolean, default=False)
    source: Mapped[str] = mapped_column(String(20), default="manual")
    status: Mapped[str] = mapped_column(String(10), default="new")
    stage: Mapped[int] = mapped_column(Integer, default=0)
    lapses: Mapped[int] = mapped_column(Integer, default=0)
    added_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    first_learned_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    interval_days: Mapped[int] = mapped_column(Integer, default=0)


class VocabularyReview(Base):
    __tablename__ = "vocabulary_reviews"
    __table_args__ = (Index("ix_vocabulary_reviews_user_time", "user_id", "reviewed_at"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = user_fk(index=False)
    vocabulary_id: Mapped[int] = mapped_column(ForeignKey("vocabulary.id", ondelete="CASCADE"), index=True)
    mode: Mapped[str] = mapped_column(String(20))
    rating: Mapped[str] = mapped_column(String(6))
    was_new: Mapped[bool] = mapped_column(Boolean, default=False)
    previous_interval: Mapped[int] = mapped_column(Integer, default=0)
    new_interval: Mapped[int] = mapped_column(Integer, default=0)
    reviewed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


# ---------------------------------------------------------------- grammar
class GrammarTopic(Base):
    __tablename__ = "grammar_topics"
    id: Mapped[int] = mapped_column(primary_key=True)
    slug: Mapped[str] = mapped_column(String(60), unique=True)
    title: Mapped[str] = mapped_column(String(120))
    position: Mapped[int] = mapped_column(Integer)
    explanation: Mapped[str] = mapped_column(Text)
    explanation_az: Mapped[str] = mapped_column(Text, default="")
    rules: Mapped[list[str]] = mapped_column(JSONB, default=list)
    examples: Mapped[list[str]] = mapped_column(JSONB, default=list)
    common_mistakes: Mapped[list[Any]] = mapped_column(JSONB, default=list)


class GrammarExercise(Timestamped, Base):
    __tablename__ = "grammar_exercises"
    id: Mapped[int] = mapped_column(primary_key=True)
    key: Mapped[str | None] = mapped_column(String(80), unique=True)
    topic_id: Mapped[int] = mapped_column(ForeignKey("grammar_topics.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    exercise_type: Mapped[str] = mapped_column(String(20))
    difficulty: Mapped[str] = mapped_column(String(12), default="standard")
    prompt: Mapped[str] = mapped_column(Text)
    options: Mapped[list[str]] = mapped_column(JSONB, default=list)
    answers: Mapped[list[str]] = mapped_column(JSONB)
    explanation: Mapped[str] = mapped_column(Text)
    source: Mapped[str] = mapped_column(String(10), default="bundled")
    topic: Mapped[GrammarTopic] = relationship()


class GrammarAnswer(Base):
    __tablename__ = "grammar_answers"
    __table_args__ = (Index("ix_grammar_answers_user_time", "user_id", "answered_at"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = user_fk(index=False)
    exercise_id: Mapped[int] = mapped_column(ForeignKey("grammar_exercises.id", ondelete="CASCADE"), index=True)
    answer: Mapped[str] = mapped_column(Text)
    is_correct: Mapped[bool] = mapped_column(Boolean)
    answered_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class GrammarError(SoftDelete, Base):
    """One distinct mistake. `occurrences` counts repeats; every repeat is dated in grammar_error_events."""
    __tablename__ = "grammar_errors"
    __table_args__ = (UniqueConstraint("user_id", "fingerprint"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = user_fk()
    fingerprint: Mapped[str] = mapped_column(String(64))
    category: Mapped[str] = mapped_column(String(60), index=True)
    original: Mapped[str] = mapped_column(Text)
    corrected: Mapped[str] = mapped_column(Text)
    explanation: Mapped[str] = mapped_column(Text, default="")
    occurrences: Mapped[int] = mapped_column(Integer, default=1)
    first_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    resolved: Mapped[bool] = mapped_column(Boolean, default=False)
    events: Mapped[list["GrammarErrorEvent"]] = relationship(cascade="all, delete-orphan")


class GrammarErrorEvent(Base):
    __tablename__ = "grammar_error_events"
    __table_args__ = (Index("ix_grammar_error_events_user_time", "user_id", "occurred_at"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = user_fk(index=False)
    error_id: Mapped[int] = mapped_column(ForeignKey("grammar_errors.id", ondelete="CASCADE"), index=True)
    source_type: Mapped[str] = mapped_column(String(20))
    source_id: Mapped[int | None] = mapped_column(Integer)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


# ------------------------------------------------------------------ mocks
class MockExamination(SoftDelete, Base):
    __tablename__ = "mock_examinations"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = user_fk()
    title: Mapped[str] = mapped_column(String(200))
    kind: Mapped[str] = mapped_column(String(20))
    ielts_type: Mapped[str] = mapped_column(String(10))
    config: Mapped[dict[str, Any]] = mapped_column(JSONB)
    stage_index: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String(12), default="in_progress")
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    results: Mapped[list["MockExamResult"]] = relationship(cascade="all, delete-orphan", order_by="MockExamResult.id")


class MockExamResult(Base):
    __tablename__ = "mock_exam_results"
    __table_args__ = (UniqueConstraint("mock_id", "skill"), *band_check("band"))
    id: Mapped[int] = mapped_column(primary_key=True)
    mock_id: Mapped[int] = mapped_column(ForeignKey("mock_examinations.id", ondelete="CASCADE"))
    skill: Mapped[str] = mapped_column(String(10))
    raw_score: Mapped[int | None] = mapped_column(Integer)
    band: Mapped[float | None] = mapped_column(Float)
    details: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    completed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


# ---------------------------------------------------------------- planner
class StudyPlan(Timestamped, Base):
    __tablename__ = "study_plans"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = user_fk()
    name: Mapped[str] = mapped_column(String(120))
    # template: {"0": [{"title","skill","minutes","link"}], ... "6": [...]}; 0 = Monday
    template: Mapped[dict[str, Any]] = mapped_column(JSONB)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    generated_until: Mapped[date | None] = mapped_column(Date)


class StudyTask(Timestamped, SoftDelete, Base):
    __tablename__ = "study_tasks"
    __table_args__ = (
        Index("ix_study_tasks_user_date", "user_id", "scheduled_date"),
        CheckConstraint("status IN ('pending','completed','skipped')", name="status"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = user_fk(index=False)
    plan_id: Mapped[int | None] = mapped_column(ForeignKey("study_plans.id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(String(300))
    notes: Mapped[str] = mapped_column(Text, default="")
    skill: Mapped[str] = mapped_column(String(20), default="general")
    link: Mapped[str] = mapped_column(String(200), default="")
    minutes: Mapped[int] = mapped_column(Integer, default=30)
    scheduled_date: Mapped[date] = mapped_column(Date)
    original_date: Mapped[date | None] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(10), default="pending")
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    source: Mapped[str] = mapped_column(String(16), default="personal")
    position: Mapped[int] = mapped_column(Integer, default=0)


# -------------------------------------------------------------- analytics
class PerformanceHistory(Base):
    """One row per scored activity; the single source for every band and accuracy chart."""
    __tablename__ = "performance_history"
    __table_args__ = (
        Index("ix_performance_user_skill_time", "user_id", "skill", "recorded_at"),
        UniqueConstraint("user_id", "source_type", "source_id", "skill"),
        *band_check("band"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = user_fk(index=False)
    skill: Mapped[str] = mapped_column(String(20))
    band: Mapped[float | None] = mapped_column(Float)
    accuracy: Mapped[float | None] = mapped_column(Float)
    weight: Mapped[float] = mapped_column(Float, default=1)
    method: Mapped[str] = mapped_column(String(10), default="")
    details: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    source_type: Mapped[str] = mapped_column(String(30))
    source_id: Mapped[int] = mapped_column(Integer)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class AIAssessment(Timestamped, Base):
    """Full audit record of every assessment, AI or local."""
    __tablename__ = "ai_assessments"
    __table_args__ = (Index("ix_ai_assessments_user_time", "user_id", "created_at"), *band_check("estimated_band"))
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = user_fk(index=False)
    skill: Mapped[str] = mapped_column(String(10))
    source_id: Mapped[int] = mapped_column(Integer)
    original_answer: Mapped[str] = mapped_column(Text)
    corrected_answer: Mapped[str] = mapped_column(Text, default="")
    criterion_scores: Mapped[dict[str, Any]] = mapped_column(JSONB)
    estimated_band: Mapped[float | None] = mapped_column(Float)
    feedback: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    recommendations: Mapped[list[Any]] = mapped_column(JSONB, default=list)
    provider: Mapped[str] = mapped_column(String(20))
    model: Mapped[str] = mapped_column(String(120))
    assessment_version: Mapped[str] = mapped_column(String(20))
