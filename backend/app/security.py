"""Local authentication, password hashing and encryption of stored API keys."""
from __future__ import annotations

import hashlib
import os
import secrets
import threading
import time
from datetime import timedelta

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from cryptography.fernet import Fernet, InvalidToken
from fastapi import Depends, HTTPException, Request, Response
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from .config import SECRET_KEY_FILE
from .database import get_db
from .models import AuthSession, User, utcnow

COOKIE = "ielts_session"
SESSION_DAYS = 30
_hasher = PasswordHasher()
_DUMMY_HASH = _hasher.hash("timing-equaliser")


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password: str, hashed: str | None) -> bool:
    try:
        return _hasher.verify(hashed or _DUMMY_HASH, password) and hashed is not None
    except (VerificationError, InvalidHashError):
        return False


# ---------------------------------------------------------------- secrets
def _fernet() -> Fernet:
    if not SECRET_KEY_FILE.exists():
        fd = os.open(SECRET_KEY_FILE, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "wb") as handle:
            handle.write(Fernet.generate_key())
    return Fernet(SECRET_KEY_FILE.read_bytes().strip())


def encrypt_secret(value: str) -> str:
    return _fernet().encrypt(value.encode()).decode()


def decrypt_secret(value: str | None) -> str | None:
    """None when nothing is stored or when the key file changed (e.g. a backup restored on another computer)."""
    if not value:
        return None
    try:
        return _fernet().decrypt(value.encode()).decode()
    except InvalidToken:
        return None


# --------------------------------------------------------------- throttle
_failures: dict[str, list[float]] = {}
_failures_lock = threading.Lock()
MAX_FAILURES, WINDOW = 5, 300


def check_throttle(key: str) -> None:
    with _failures_lock:
        recent = [t for t in _failures.get(key, []) if time.monotonic() - t < WINDOW]
        _failures[key] = recent
        if len(recent) >= MAX_FAILURES:
            wait = int(WINDOW - (time.monotonic() - recent[0])) + 1
            raise HTTPException(429, f"Too many failed attempts. Try again in {wait} seconds.", {"Retry-After": str(wait)})


def note_failure(key: str) -> None:
    with _failures_lock:
        _failures.setdefault(key, []).append(time.monotonic())


def clear_failures(key: str) -> None:
    with _failures_lock:
        _failures.pop(key, None)


# --------------------------------------------------------------- sessions
def _digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def start_session(db: Session, response: Response, user: User) -> None:
    token = secrets.token_urlsafe(32)
    db.execute(delete(AuthSession).where(AuthSession.expires_at < utcnow()))
    db.add(AuthSession(user_id=user.id, token_hash=_digest(token), expires_at=utcnow() + timedelta(days=SESSION_DAYS)))
    user.last_login_at = utcnow()
    response.set_cookie(COOKIE, token, max_age=SESSION_DAYS * 86400, httponly=True, samesite="strict", path="/")


def end_session(db: Session, request: Request, response: Response) -> None:
    token = request.cookies.get(COOKIE)
    if token:
        db.execute(delete(AuthSession).where(AuthSession.token_hash == _digest(token)))
    response.delete_cookie(COOKIE, path="/")


def current_user(request: Request, db: Session = Depends(get_db, scope="function")) -> User:
    token = request.cookies.get(COOKIE)
    user = None
    if token:
        user = db.scalar(
            select(User).join(AuthSession, AuthSession.user_id == User.id)
            .where(AuthSession.token_hash == _digest(token), AuthSession.expires_at > utcnow())
        )
    if user is None:
        raise HTTPException(401, "Please sign in.")
    return user
