"""Server-side transcription: local Whisper (optional install) or an OpenAI-compatible speech service."""
from __future__ import annotations

import importlib.util
import threading
from pathlib import Path

from ..config import DATA_DIR
from ..models import UserSettings
from ..security import decrypt_secret
from .ai import AIError, AINotConfigured, _raise_for_status, speech_post

_lock = threading.Lock()
_models: dict[str, object] = {}


def whisper_installed() -> bool:
    return importlib.util.find_spec("faster_whisper") is not None


def transcribe(settings: UserSettings, path: Path, mime_type: str) -> tuple[str, str]:
    """Returns (transcript, source)."""
    if settings.transcription_provider == "whisper":
        return _whisper(path, settings.transcription_model or "small.en"), "whisper"
    if settings.transcription_provider == "openai":
        return _remote(settings, path, mime_type), "service"
    raise AINotConfigured("Automatic transcription on the server is not configured. Use live browser transcription, type the transcript, or choose a speech service in Settings.")


def _whisper(path: Path, name: str) -> str:
    if not whisper_installed():
        raise AINotConfigured("Offline transcription is not installed. Run install-offline-transcription.bat once, then restart the application.")
    from faster_whisper import WhisperModel

    with _lock:
        if name not in _models:
            try:
                _models[name] = WhisperModel(name, device="cpu", compute_type="int8", download_root=str(DATA_DIR / "whisper"))
            except Exception as exc:  # the library raises many types: missing model, no network, bad name
                raise AIError(f"The Whisper model “{name}” could not be loaded. The first use needs an internet connection to download it.") from exc
        # no initial_prompt: a prompt with hesitations made the model skip long parts of an answer
        segments, _ = _models[name].transcribe(str(path), language="en", vad_filter=True)  # type: ignore[attr-defined]
        return " ".join(s.text.strip() for s in segments).strip()


def _remote(settings: UserSettings, path: Path, mime_type: str) -> str:
    if not settings.transcription_base_url or not settings.transcription_model:
        raise AINotConfigured("Enter the base URL and model of the speech service in Settings.")
    with path.open("rb") as handle:
        response = speech_post(settings.transcription_base_url, decrypt_secret(settings.transcription_api_key_encrypted), "/audio/transcriptions",
                               files={"file": (path.name, handle, mime_type.split(";")[0])}, data={"model": settings.transcription_model, "language": "en", "response_format": "json"})
    _raise_for_status(response, settings.transcription_model)
    try:
        return str(response.json()["text"]).strip()
    except (ValueError, KeyError, TypeError) as exc:
        raise AIError("The speech service answered in an unexpected format.") from exc
