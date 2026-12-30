"""Shared FastAPI dependencies and small helpers used by the routers."""
from __future__ import annotations

from typing import Annotated, Any, TypeVar

from fastapi import Depends, HTTPException
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select
from sqlalchemy.orm import Session

from .database import get_db
from .models import User
from .security import current_user

# scope="function": the transaction is committed before the reply is sent, so "saved" always means saved
DB = Annotated[Session, Depends(get_db, scope="function")]
CurrentUser = Annotated[User, Depends(current_user)]
T = TypeVar("T")


class Body(BaseModel):
    """Request bodies reject unknown fields."""
    model_config = ConfigDict(extra="forbid")


def owned(db: Session, model: type[T], item_id: int, user: User, *, deleted: bool = False, lock: bool = False) -> T:
    """Load a row that belongs to the user or answer 404."""
    query = select(model).where(model.id == item_id, model.user_id == user.id)  # type: ignore[attr-defined]
    if hasattr(model, "deleted_at") and not deleted:
        query = query.where(model.deleted_at.is_(None))  # type: ignore[attr-defined]
    if lock:
        query = query.with_for_update().execution_options(populate_existing=True)
    row = db.scalar(query)
    if row is None:
        raise HTTPException(404, "This item does not exist or has been deleted.")
    return row


def pick(row: Any, *names: str) -> dict[str, Any]:
    return {name: getattr(row, name) for name in names}
