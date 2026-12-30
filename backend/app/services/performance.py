"""Performance history and the skill estimates that every screen shares."""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from ..models import PerformanceHistory, utcnow
from .scoring import overall_band, round_overall

SKILLS = ("speaking", "writing", "listening", "reading")
RECENT = 8
DECAY = 0.8


def record(db: Session, user_id: int, skill: str, source_type: str, source_id: int, *, band: float | None = None, accuracy: float | None = None,
           weight: float = 1.0, method: str = "", details: dict | None = None, at: datetime | None = None) -> None:
    """Insert or refresh the single history row of an activity."""
    values = {"band": band, "accuracy": accuracy, "weight": weight, "method": method, "details": details or {}}
    statement = insert(PerformanceHistory).values(user_id=user_id, skill=skill, source_type=source_type, source_id=source_id, recorded_at=at or utcnow(), **values)
    db.execute(statement.on_conflict_do_update(index_elements=["user_id", "source_type", "source_id", "skill"], set_=values))


def forget(db: Session, user_id: int, source_type: str, source_id: int) -> None:
    db.execute(delete(PerformanceHistory).where(PerformanceHistory.user_id == user_id, PerformanceHistory.source_type == source_type, PerformanceHistory.source_id == source_id))


def weighted_estimate(rows: list[tuple[float, float]]) -> float | None:
    """rows: (band, weight), newest first. Recent and better-evidenced results count more."""
    rows = rows[:RECENT]
    total = sum(w * DECAY ** i for i, (_, w) in enumerate(rows))
    return sum(b * w * DECAY ** i for i, (b, w) in enumerate(rows)) / total if total else None


def estimates(db: Session, user_id: int, until: datetime | None = None) -> dict:
    """Current estimated band for each skill; `overall` only exists when all four skills have evidence."""
    skills: dict[str, dict] = {}
    for skill in SKILLS:
        query = select(PerformanceHistory.band, PerformanceHistory.weight, PerformanceHistory.method, PerformanceHistory.recorded_at).where(
            PerformanceHistory.user_id == user_id, PerformanceHistory.skill == skill, PerformanceHistory.band.is_not(None))
        if until:
            query = query.where(PerformanceHistory.recorded_at < until)
        rows = db.execute(query.order_by(PerformanceHistory.recorded_at.desc(), PerformanceHistory.id.desc()).limit(RECENT)).all()
        value = weighted_estimate([(r.band, r.weight) for r in rows])
        skills[skill] = {"band": round_overall(value) if value is not None else None, "raw": round(value, 2) if value is not None else None, "results": len(rows),
                         "offline_only": bool(rows) and all(r.method == "local" for r in rows)}
    bands = [skills[s]["band"] for s in ("listening", "reading", "writing", "speaking")]
    overall = overall_band(*bands) if all(b is not None for b in bands) else None
    return {"skills": skills, "overall": overall, "missing": [s for s in SKILLS if skills[s]["band"] is None]}
