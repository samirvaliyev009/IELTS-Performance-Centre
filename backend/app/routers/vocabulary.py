from __future__ import annotations

import random
import re
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Query
from pydantic import Field, field_validator
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..deps import DB, Body, CurrentUser, owned, pick
from ..models import User, Vocabulary, VocabularyReview, utcnow
from ..services import activity, ai, dictionary, srs
from ..services.clock import day_range, today

router = APIRouter(prefix="/api/vocabulary", tags=["vocabulary"])
FIELDS = ("id", "word", "ipa", "cefr", "part_of_speech", "definition", "translation_az", "synonyms", "antonyms", "collocations", "examples", "topic", "ielts_focus", "source", "status", "stage", "lapses", "added_at",
          "last_reviewed_at", "due_at", "interval_days")
Mode = Literal["en_az", "az_en", "definition", "sentence", "collocation"]


def view(row: Vocabulary) -> dict:
    return pick(row, *FIELDS)


class WordBody(Body):
    word: str = Field(min_length=1, max_length=160)
    ipa: str = Field("", max_length=160)
    cefr: Literal["", "A1", "A2", "B1", "B2", "C1", "C2"] = ""
    part_of_speech: str = Field("", max_length=40)
    definition: str = Field("", max_length=2000)
    translation_az: str = Field("", max_length=1000)
    synonyms: list[str] = Field(default_factory=list, max_length=20)
    antonyms: list[str] = Field(default_factory=list, max_length=20)
    collocations: list[str] = Field(default_factory=list, max_length=20)
    examples: list[str] = Field(default_factory=list, max_length=10)
    topic: str = Field("General", max_length=80)
    ielts_focus: bool = False
    source: Literal["manual", "speaking", "writing", "listening", "reading", "grammar"] = "manual"

    @field_validator("word")
    @classmethod
    def clean_word(cls, value: str) -> str:
        value = re.sub(r"\s+", " ", value).strip()
        if not re.search(r"[A-Za-z]", value):
            raise ValueError("Enter an English word or phrase")
        return value

    @field_validator("synonyms", "antonyms", "collocations", "examples")
    @classmethod
    def clean_list(cls, value: list[str]) -> list[str]:
        return list(dict.fromkeys(x.strip()[:300] for x in value if x.strip()))


class StatusBody(Body):
    status: Literal["new", "learning", "reviewing", "mastered"]


def _live(user: User):
    return select(Vocabulary).where(Vocabulary.user_id == user.id, Vocabulary.deleted_at.is_(None))


@router.get("")
def words(user: CurrentUser, db: DB, q: str = "", status: Literal["", "new", "learning", "reviewing", "mastered"] = "", topic: str = "", cefr: str = "", ielts: bool | None = None, due: bool = False,
          sort: Literal["newest", "alphabetical", "due"] = "newest", offset: Annotated[int, Query(ge=0)] = 0, limit: Annotated[int, Query(ge=1, le=200)] = 30) -> dict:
    query = _live(user)
    if q.strip():
        term = q.strip()
        query = query.where(or_(Vocabulary.word.icontains(term, autoescape=True), Vocabulary.definition.icontains(term, autoescape=True), Vocabulary.translation_az.icontains(term, autoescape=True)))
    if status:
        query = query.where(Vocabulary.status == status)
    if topic:
        query = query.where(Vocabulary.topic == topic)
    if cefr:
        query = query.where(Vocabulary.cefr == cefr)
    if ielts is not None:
        query = query.where(Vocabulary.ielts_focus.is_(ielts))
    if due:
        query = query.where(Vocabulary.status != "new", Vocabulary.due_at < day_range(today(), today())[1])
    total = db.scalar(select(func.count()).select_from(query.subquery()))
    order = {"newest": [Vocabulary.added_at.desc(), Vocabulary.id.desc()], "alphabetical": [func.lower(Vocabulary.word)], "due": [Vocabulary.due_at.asc().nulls_last(), Vocabulary.id]}[sort]
    return {"total": total, "items": [view(v) for v in db.scalars(query.order_by(*order).offset(offset).limit(limit))]}


@router.get("/summary")
def summary(user: CurrentUser, db: DB) -> dict:
    statuses = dict(db.execute(select(Vocabulary.status, func.count()).where(Vocabulary.user_id == user.id, Vocabulary.deleted_at.is_(None)).group_by(Vocabulary.status)).all())
    topics = db.execute(select(Vocabulary.topic, func.count()).where(Vocabulary.user_id == user.id, Vocabulary.deleted_at.is_(None)).group_by(Vocabulary.topic).order_by(Vocabulary.topic)).all()
    return {"statuses": {s: statuses.get(s, 0) for s in ("new", "learning", "reviewing", "mastered")}, "total": sum(statuses.values()), "topics": [{"topic": t, "count": n} for t, n in topics], **activity.vocabulary_today(db, user.id),
            "daily_new_words": user.settings.daily_new_words, "daily_review_words": user.settings.daily_review_words}


@router.get("/lookup")
def lookup(user: CurrentUser, db: DB, term: Annotated[str, Query(min_length=1, max_length=80)]) -> dict:
    """Works offline. Also reports whether the word is already in the learner's list."""
    card = dictionary.lookup(term)
    base = card["word"] if card else term.strip().lower()
    saved = db.scalar(_live(user).where(func.lower(Vocabulary.word).in_({base, term.strip().lower()})).limit(1))
    return {"found": card is not None, "entry": card, "saved": view(saved) if saved else None, "ai_ready": ai.configured(user.settings)}


class Enrich(Body):
    word: str = Field(min_length=1, max_length=160)
    context: str = Field("", max_length=1000)


@router.post("/enrich")
def enrich(body: Enrich, user: CurrentUser) -> dict:
    return ai.enrich_word(user.settings, body.word.strip(), body.context).model_dump()


@router.post("", status_code=201)
def add(body: WordBody, user: CurrentUser, db: DB) -> dict:
    values = body.model_dump()
    card = dictionary.lookup(body.word)
    if card:  # fill only what was left empty
        sense = next((s for s in card["senses"] if s["part_of_speech"] == body.part_of_speech), None) or (card["senses"][0] if card["senses"] else None)
        values["ipa"] = values["ipa"] or card["ipa"]
        values["cefr"] = values["cefr"] or card["cefr"]
        if sense:
            values["part_of_speech"] = values["part_of_speech"] or sense["part_of_speech"]
            values["definition"] = values["definition"] or sense["definition"]
            values["synonyms"] = values["synonyms"] or sense["synonyms"]
            values["antonyms"] = values["antonyms"] or sense["antonyms"]
            values["examples"] = values["examples"] or ([sense["example"]] if sense["example"] else [])
    values["topic"] = values["topic"].strip() or "General"
    row = Vocabulary(user_id=user.id, **values)
    db.add(row)
    _flush_unique(db)
    return view(row)


def _flush_unique(db: Session) -> None:
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(409, "This word is already in your vocabulary list.") from exc


@router.put("/{word_id}")
def update(word_id: int, body: WordBody, user: CurrentUser, db: DB) -> dict:
    row = owned(db, Vocabulary, word_id, user)
    for name, value in body.model_dump(exclude={"source"}).items():
        setattr(row, name, value)
    _flush_unique(db)
    return view(row)


@router.patch("/{word_id}/status")
def set_status(word_id: int, body: StatusBody, user: CurrentUser, db: DB) -> dict:
    """Manual change, e.g. to mark a word that is already known as mastered."""
    row = owned(db, Vocabulary, word_id, user)
    row.status = body.status
    if body.status == "new":
        row.stage, row.interval_days, row.due_at, row.first_learned_at = 0, 0, None, None
    else:
        intervals = user.settings.srs_intervals
        wanted = {"learning": 1, "reviewing": 7, "mastered": user.settings.srs_mastered_days}[body.status]
        row.stage = next((i for i, days in enumerate(intervals, 1) if days >= wanted), len(intervals))
        row.interval_days = intervals[row.stage - 1]
        row.due_at = utcnow() + srs.timedelta(days=row.interval_days)
        row.first_learned_at = row.first_learned_at or utcnow()
    return view(row)


@router.delete("/{word_id}")
def delete(word_id: int, user: CurrentUser, db: DB) -> dict:
    owned(db, Vocabulary, word_id, user).deleted_at = utcnow()
    return {"ok": True, "recycle_bin": True}


# --------------------------------------------------------------- practice
def _blank(sentence: str, word: str) -> tuple[str, str] | None:
    """Replaces the word or phrase (also inflected) in a sentence; returns the gapped text and the missing form."""
    parts = []
    for part in word.split():
        stem = part[:-1] if len(part) > 4 and part[-1].lower() in "ey" else part
        parts.append(re.escape(stem) + (r"\w{0,4}" if len(part) > 3 else ""))
    match = re.search(r"\b" + r"\s+".join(parts) + r"(?!\w)", sentence, re.I)
    return (sentence[: match.start()] + "_____" + sentence[match.end():], match[0]) if match else None


def _card(row: Vocabulary, mode: str, pool: list[Vocabulary], rng: random.Random) -> dict | None:
    base = {"id": row.id, "word": row.word, "status": row.status, "mode": mode, "details": view(row), "options": []}
    if mode == "en_az":
        return base | {"prompt": row.word, "answer": row.translation_az, "hint": row.part_of_speech} if row.translation_az else None
    if mode == "az_en":
        return base | {"prompt": row.translation_az, "answer": row.word, "hint": row.part_of_speech} if row.translation_az else None
    if mode == "definition":
        others = [w.word for w in pool if w.id != row.id and w.word.lower() != row.word.lower()]
        same = [w.word for w in pool if w.id != row.id and w.part_of_speech == row.part_of_speech and w.word.lower() != row.word.lower()]
        choices = same if len(same) >= 3 else others
        if not row.definition or len(choices) < 3:
            return None
        options = [row.word, *rng.sample(sorted(set(choices)), 3)]
        rng.shuffle(options)
        return base | {"prompt": row.definition, "answer": row.word, "hint": row.part_of_speech, "options": options}
    source = row.examples if mode == "sentence" else row.collocations
    gaps = [g for text in source if (g := _blank(text, row.word))]
    if not gaps:
        return None
    prompt, answer = rng.choice(gaps)
    hint = f"{answer[0]}… ({len(answer)} letters)" if mode == "sentence" else (row.definition or row.translation_az)
    return base | {"prompt": prompt, "answer": answer, "hint": hint}


@router.get("/practice")
def practice(user: CurrentUser, db: DB, mode: Mode = "en_az", scope: Literal["daily", "new", "due", "all", "ielts"] = "daily", topic: str = "", limit: Annotated[int, Query(ge=1, le=100)] = 30) -> dict:
    """daily = due reviews and new words up to the daily targets in Settings."""
    settings, counts = user.settings, activity.vocabulary_today(db, user.id)
    end = day_range(today(), today())[1]
    base = _live(user)
    if topic:
        base = base.where(Vocabulary.topic == topic)
    due = base.where(Vocabulary.status != "new", Vocabulary.due_at < end).order_by(Vocabulary.due_at)
    new = base.where(Vocabulary.status == "new").order_by(Vocabulary.ielts_focus.desc(), Vocabulary.added_at.desc(), Vocabulary.id)
    if scope == "daily":
        rows = [*db.scalars(due.limit(max(0, settings.daily_review_words - counts["reviewed_today"]))), *db.scalars(new.limit(max(0, settings.daily_new_words - counts["new_today"])))]
    elif scope == "new":
        rows = list(db.scalars(new.limit(limit)))
    elif scope == "due":
        rows = list(db.scalars(due.limit(limit)))
    else:
        query = base.where(Vocabulary.ielts_focus.is_(True)) if scope == "ielts" else base
        rows = list(db.scalars(query.order_by(func.random()).limit(limit)))
    rng = random.Random()
    pool = list(db.scalars(_live(user))) if mode == "definition" else []
    # a word without a suitable example is still practised, as a plain translation card
    cards = [c for row in rows if (c := _card(row, mode, pool, rng) or _card(row, "az_en" if mode != "az_en" else "en_az", pool, rng))]
    return {"cards": cards[:limit], "skipped": len(rows) - len(cards), "counts": counts}


class Review(Body):
    rating: Literal["again", "hard", "good", "easy"]
    mode: Mode


@router.post("/{word_id}/review")
def review(word_id: int, body: Review, user: CurrentUser, db: DB) -> dict:
    row = owned(db, Vocabulary, word_id, user, lock=True)
    previous, new, was_new = srs.apply(row, body.rating, user.settings)
    db.add(VocabularyReview(user_id=user.id, vocabulary_id=row.id, mode=body.mode, rating=body.rating, was_new=was_new, previous_interval=previous, new_interval=new))
    db.flush()
    return {"word": view(row), "counts": activity.vocabulary_today(db, user.id)}
