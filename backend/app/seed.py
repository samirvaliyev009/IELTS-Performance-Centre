"""Loads the bundled content. Safe to run at every start: rows are matched by key and updated in place."""
from __future__ import annotations

import json
from collections.abc import Iterator

from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import AUDIO_DIR, CONTENT_DIR
from .content.grammar_a import TOPICS_A
from .content.grammar_b import TOPICS_B
from .content.listening_1 import TEST_1
from .content.listening_2 import TEST_2
from .content.reading_academic_1 import ACADEMIC_1
from .content.reading_academic_2 import ACADEMIC_2
from .content.reading_general import GENERAL_1, GENERAL_2
from .content.speaking_part1 import PART1
from .content.speaking_part2_a import CUES_A
from .content.speaking_part2_b import CUES_B
from .content.writing_task1 import ACADEMIC, GENERAL
from .content.writing_task2_a import ESSAYS_A
from .content.writing_task2_b import ESSAYS_B
from .models import (GrammarExercise, GrammarTopic, ListeningQuestion, ListeningTest, ReadingQuestion, ReadingTest, SpeakingQuestion, Vocabulary, WritingQuestion)


def _upsert(db: Session, model, key_column: str, key: str, **values):
    row = db.scalar(select(model).where(getattr(model, key_column) == key))
    if row is None:
        row = model(**{key_column: key}, **values)
        db.add(row)
    else:
        for name, value in values.items():
            if getattr(row, name) != value:
                setattr(row, name, value)
    db.flush()
    return row


def _speaking(db: Session) -> None:
    for topic, items in PART1.items():
        for number, (question, model) in enumerate(items, 1):
            _upsert(db, SpeakingQuestion, "key", f"p1-{topic.lower().replace(' ', '-')}-{number}", part=1, topic=topic, question=question, model_answer=model)
    for cue in CUES_A + CUES_B:
        card = _upsert(db, SpeakingQuestion, "key", f"p2-{cue['key']}", part=2, topic=cue["topic"], question=cue["question"], bullets=cue["bullets"], model_answer=cue["model"], vocabulary=[list(v) for v in cue["vocabulary"]])
        for number, (question, model) in enumerate(cue["part3"], 1):
            _upsert(db, SpeakingQuestion, "key", f"p3-{cue['key']}-{number}", part=3, topic=cue["topic"], question=question, model_answer=model, parent_id=card.id)


def _writing(db: Session) -> None:
    for task, ielts_type, items in ((1, "academic", ACADEMIC), (1, "general", GENERAL), (2, "both", ESSAYS_A + ESSAYS_B)):
        for item in items:
            _upsert(db, WritingQuestion, "key", item["key"], task=task, ielts_type=ielts_type, category=item["category"], title=item["title"], prompt=item["prompt"], visual=item.get("visual"),
                    model_answer=item["model"], vocabulary=[list(v) for v in item["vocabulary"]])


def _group(group: dict) -> dict:
    """The part of a question group that may be shown while a test is running."""
    return {k: group[k] for k in ("key", "type", "instruction", "layout", "options", "map") if group.get(k) is not None}


def _questions(db: Session, model, test_id: int, sections: list[dict]) -> None:
    existing = {q.number: q for q in db.scalars(select(model).where(model.test_id == test_id))}
    for section_number, section in enumerate(sections, 1):
        for group in section["groups"]:
            for q in group["questions"]:
                values = {"section": section_number, "group_key": group["key"], "question_type": group["type"], "prompt": q.get("prompt") or "", "options": q.get("options") or [], "answers": q["answers"], "explanation": q["explanation"]}
                row = existing.get(q["n"])
                if row is None:
                    db.add(model(test_id=test_id, number=q["n"], **values))
                else:
                    for name, value in values.items():
                        if getattr(row, name) != value:
                            setattr(row, name, value)


def _tests(db: Session) -> None:
    for test in (TEST_1, TEST_2):
        sections = []
        for number, section in enumerate(test["sections"], 1):
            info = AUDIO_DIR / f"{test['key']}-s{number}.mp3.json"
            sections.append({"title": section["title"], "context": section["context"], "transcript": [list(line) for line in section["script"] if line[0] != "PAUSE"],
                             "audio": f"{test['key']}-s{number}.mp3", "seconds": json.loads(info.read_text())["seconds"], "groups": [_group(g) for g in section["groups"]]})
        row = _upsert(db, ListeningTest, "key", test["key"], title=test["title"], description=test["description"], sections=sections, total_questions=40)
        _questions(db, ListeningQuestion, row.id, test["sections"])
    for test in (ACADEMIC_1, ACADEMIC_2, GENERAL_1, GENERAL_2):
        sections = [{"title": s["title"], "subtitle": s.get("subtitle", ""), "paragraphs": s["paragraphs"], "groups": [_group(g) for g in s["groups"]]} for s in test["sections"]]
        row = _upsert(db, ReadingTest, "key", test["key"], title=test["title"], description=test["description"], ielts_type=test["ielts_type"], sections=sections, total_questions=40)
        _questions(db, ReadingQuestion, row.id, test["sections"])


def _grammar(db: Session) -> None:
    for position, topic in enumerate(TOPICS_A + TOPICS_B, 1):
        row = _upsert(db, GrammarTopic, "slug", topic["slug"], title=topic["title"], position=position, explanation=topic["explanation"], explanation_az=topic["explanation_az"], rules=list(topic["rules"]),
                      examples=list(topic["examples"]), common_mistakes=[list(m) for m in topic["mistakes"]])
        for number, (kind, prompt, options, answers, explanation) in enumerate(topic["exercises"], 1):
            _upsert(db, GrammarExercise, "key", f"{topic['slug']}-{number}", topic_id=row.id, exercise_type=kind, prompt=prompt, options=list(options), answers=list(answers), explanation=explanation)


def run(db: Session) -> None:
    _speaking(db)
    _writing(db)
    _tests(db)
    _grammar(db)


def vocabulary_rows() -> Iterator[dict]:
    def items(text: str) -> list[str]:
        return [x.strip() for x in text.split(";") if x.strip()]

    for line in (CONTENT_DIR / "vocabulary.txt").read_text(encoding="utf-8").splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        word, ipa, cefr, pos, definition, az, synonyms, antonyms, collocations, example, topic, focus = [x.strip() for x in line.split("|")]
        yield {"word": word, "ipa": ipa, "cefr": cefr, "part_of_speech": pos, "definition": definition, "translation_az": az, "synonyms": items(synonyms), "antonyms": items(antonyms),
               "collocations": items(collocations), "examples": [example], "topic": topic, "ielts_focus": focus == "1"}


def copy_vocabulary(db: Session, user_id: int) -> None:
    """Every new account starts with its own copy of the starter list, which can be edited or deleted freely."""
    db.add_all(Vocabulary(user_id=user_id, source="starter", **row) for row in vocabulary_rows())
    db.flush()
