from __future__ import annotations

from datetime import date, time
from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import Field, field_validator

from ..deps import DB, Body, CurrentUser, pick
from ..models import UserSettings
from ..security import decrypt_secret, encrypt_secret
from ..services import ai, planner, transcription
from ..services.clock import today

router = APIRouter(prefix="/api/settings", tags=["settings"])
PLAIN = ("ielts_type", "target_overall", "target_speaking", "target_writing", "target_listening", "target_reading", "exam_date", "daily_study_minutes", "preferred_study_time", "daily_new_words", "daily_review_words",
         "srs_intervals", "srs_mastered_days", "ai_provider", "ai_base_url", "ai_model", "transcription_provider", "transcription_base_url", "transcription_model", "pronunciation_model", "audio_settings", "theme",
         "explanation_language")


class AudioSettings(Body):
    device_id: str = Field("", max_length=300)
    noise_suppression: bool = True
    echo_cancellation: bool = True
    auto_gain: bool = True
    bitrate: int = Field(64000, ge=16000, le=256000)
    live_transcription: Literal["ask", "on", "off"] = "ask"  # browser speech recognition may send audio to the browser's maker


class SettingsPatch(Body):
    ielts_type: Literal["academic", "general"] | None = None
    target_overall: float | None = Field(None, ge=1, le=9, multiple_of=0.5)
    target_speaking: float | None = Field(None, ge=1, le=9, multiple_of=0.5)
    target_writing: float | None = Field(None, ge=1, le=9, multiple_of=0.5)
    target_listening: float | None = Field(None, ge=1, le=9, multiple_of=0.5)
    target_reading: float | None = Field(None, ge=1, le=9, multiple_of=0.5)
    exam_date: date | None = None
    daily_study_minutes: int | None = Field(None, ge=5, le=960)
    preferred_study_time: time | None = None
    daily_new_words: int | None = Field(None, ge=0, le=100)
    daily_review_words: int | None = Field(None, ge=0, le=500)
    srs_intervals: list[int] | None = Field(None, min_length=3, max_length=10)
    srs_mastered_days: int | None = Field(None, ge=7, le=365)
    ai_provider: Literal["none", "anthropic", "openai"] | None = None
    ai_base_url: str | None = Field(None, max_length=300)
    ai_model: str | None = Field(None, max_length=120)
    ai_api_key: str | None = Field(None, max_length=500, description="Write-only. An empty string removes the key.")
    transcription_provider: Literal["browser", "whisper", "openai", "manual"] | None = None
    transcription_base_url: str | None = Field(None, max_length=300)
    transcription_model: str | None = Field(None, max_length=120)
    transcription_api_key: str | None = Field(None, max_length=500)
    pronunciation_model: str | None = Field(None, max_length=120)
    audio_settings: AudioSettings | None = None
    theme: Literal["light", "dark", "system"] | None = None
    explanation_language: Literal["en", "az", "both"] | None = None

    @field_validator("srs_intervals")
    @classmethod
    def growing(cls, value: list[int] | None) -> list[int] | None:
        if value is not None and (value != sorted(set(value)) or value[0] < 1 or value[-1] > 730):
            raise ValueError("Intervals must be increasing numbers of days between 1 and 730")
        return value

    @field_validator("ai_base_url", "transcription_base_url")
    @classmethod
    def web_address(cls, value: str | None) -> str | None:
        if value and not value.strip().startswith(("http://", "https://")):
            raise ValueError("The base URL must start with http:// or https://")
        return value.strip().rstrip("/") if value else value


def _mask(encrypted: str | None) -> dict:
    """The key itself never leaves the server; only whether it exists and its last four characters."""
    if not encrypted:
        return {"configured": False, "hint": ""}
    key = decrypt_secret(encrypted)
    return {"configured": key is not None, "hint": f"…{key[-4:]}" if key and len(key) >= 12 else "", "unreadable": key is None}


def view(settings: UserSettings) -> dict:
    return {**pick(settings, *PLAIN), "audio_settings": AudioSettings.model_validate(settings.audio_settings or {}).model_dump(), "ai_api_key": _mask(settings.ai_api_key_encrypted), "transcription_api_key": _mask(settings.transcription_api_key_encrypted),
            "ai_ready": ai.configured(settings), "claude_models": ai.CLAUDE_MODELS, "default_claude_model": ai.DEFAULT_CLAUDE, "whisper_installed": transcription.whisper_installed(),
            "pronunciation_ready": bool(settings.pronunciation_model and settings.transcription_base_url)}


@router.get("")
def read(user: CurrentUser) -> dict:
    return view(user.settings)


@router.patch("")
def update(body: SettingsPatch, user: CurrentUser, db: DB) -> dict:
    values = body.model_dump(exclude_unset=True)
    settings = user.settings
    if values.get("exam_date") and values["exam_date"] < today():
        raise HTTPException(422, "The exam date must be today or later.")
    for field, column in (("ai_api_key", "ai_api_key_encrypted"), ("transcription_api_key", "transcription_api_key_encrypted")):
        if field in values:
            key = (values.pop(field) or "").strip()
            setattr(settings, column, encrypt_secret(key) if key else None)
    # a key belongs to one provider and address: never send it to a different one
    if "ai_api_key" not in body.model_fields_set and settings.ai_api_key_encrypted and any(
            name in values and (values[name] or "") != getattr(settings, name) for name in ("ai_provider", "ai_base_url")) and values.get("ai_provider") != "none":
        settings.ai_api_key_encrypted = None
    if "transcription_api_key" not in body.model_fields_set and "transcription_base_url" in values and (values["transcription_base_url"] or "") != settings.transcription_base_url:
        settings.transcription_api_key_encrypted = None
    for name, value in values.items():
        if value is None and name not in ("exam_date", "preferred_study_time"):
            continue
        setattr(settings, name, value)
    db.flush()
    if "exam_date" in values:
        planner.extend(db, user)
    return view(settings)


@router.post("/test-ai")
def test_ai(user: CurrentUser) -> dict:
    return {"ok": True, "model": ai.test_connection(user.settings)}
