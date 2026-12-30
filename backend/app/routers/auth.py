from __future__ import annotations

import re

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import Field, field_validator
from sqlalchemy import delete, func, select

from .. import seed
from ..deps import DB, Body, CurrentUser
from ..models import AuthSession, StudyPlan, User, UserSettings
from ..security import (check_throttle, clear_failures, end_session, hash_password, note_failure, start_session, verify_password)
from ..services import planner

router = APIRouter(prefix="/api/auth", tags=["auth"])


class Login(Body):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=200)


class Register(Body):
    username: str = Field(min_length=3, max_length=64)
    display_name: str = Field(min_length=1, max_length=120)
    password: str = Field(min_length=8, max_length=200)
    ielts_type: str = Field("academic", pattern="^(academic|general)$")

    @field_validator("username")
    @classmethod
    def plain(cls, value: str) -> str:
        if not re.fullmatch(r"[\w.@-]+", value):
            raise ValueError("Use letters, digits, dots, hyphens or underscores")
        return value.lower()

    @field_validator("display_name")
    @classmethod
    def not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Enter a name")
        return value.strip()


class ChangePassword(Body):
    current_password: str = Field(max_length=200)
    new_password: str = Field(min_length=8, max_length=200)


def me(user: User) -> dict:
    return {"id": user.id, "username": user.username, "display_name": user.display_name, "created_at": user.created_at, "theme": user.settings.theme, "ielts_type": user.settings.ielts_type}


@router.get("/status")
def status(db: DB) -> dict:
    return {"has_users": db.scalar(select(func.count()).select_from(User)) > 0}  # type: ignore[operator]


@router.post("/register", status_code=201)
def register(body: Register, response: Response, db: DB) -> dict:
    if db.scalar(select(User.id).where(User.username == body.username)):
        raise HTTPException(409, "This username is already taken.")
    user = User(username=body.username, display_name=body.display_name, password_hash=hash_password(body.password))
    user.settings = UserSettings(ielts_type=body.ielts_type)
    db.add(user)
    db.flush()
    seed.copy_vocabulary(db, user.id)
    db.add(StudyPlan(user_id=user.id, name="My weekly plan", template=planner.default_template(user.settings.daily_study_minutes)))
    db.flush()
    planner.extend(db, user)
    start_session(db, response, user)
    return me(user)


@router.post("/login")
def login(body: Login, response: Response, db: DB) -> dict:
    username = body.username.strip().lower()
    check_throttle(username)
    user = db.scalar(select(User).where(User.username == username))
    if not verify_password(body.password, user.password_hash if user else None) or user is None:
        note_failure(username)
        raise HTTPException(401, "The username or password is not correct.")
    clear_failures(username)
    start_session(db, response, user)
    return me(user)


@router.post("/logout")
def logout(request: Request, response: Response, db: DB) -> dict:
    end_session(db, request, response)
    return {"ok": True}


@router.get("/me")
def who(user: CurrentUser) -> dict:
    return me(user)


@router.post("/password")
def change_password(body: ChangePassword, response: Response, user: CurrentUser, db: DB) -> dict:
    check_throttle(f"pw:{user.id}")
    if not verify_password(body.current_password, user.password_hash):
        note_failure(f"pw:{user.id}")
        raise HTTPException(400, "The current password is not correct.")
    user.password_hash = hash_password(body.new_password)
    db.execute(delete(AuthSession).where(AuthSession.user_id == user.id))  # sign out everywhere else
    start_session(db, response, user)
    return {"ok": True}
