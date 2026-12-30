"""Answer checking for listening, reading and grammar."""
from __future__ import annotations

import re

LETTER_TYPES = {"multiple_choice", "matching", "map_labelling", "matching_headings", "matching_information", "matching_names", "true_false_not_given", "yes_no_not_given"}
SHORT = {"T": "TRUE", "F": "FALSE", "NG": "NOT GIVEN", "Y": "YES", "N": "NO", "NOTGIVEN": "NOT GIVEN"}


def normalise(text: str) -> str:
    text = text.lower().replace("’", "'").replace("‘", "'").replace("–", "-").replace("£", "").replace("$", "").replace("€", "")
    text = re.sub(r"(?<=\d),(?=\d{3}\b)", "", text)
    text = re.sub(r"(?<=\d)\s*(?=(?:am|pm|a\.m\.|p\.m\.|km|kg|cm|mm|m|g)\b)", "", text)
    text = text.replace("a.m.", "am").replace("p.m.", "pm").replace("%", " percent ").replace("per cent", "percent")
    text = re.sub(r"[-/]", " ", text)
    text = re.sub(r"[^\w\s'.:]", " ", text)
    text = re.sub(r"\.(?!\d)", " ", text)
    text = re.sub(r"^\s*(?:the|a|an)\s+(?=\S)", "", text)
    return re.sub(r"\s+", " ", text).strip()


def is_correct(question_type: str, given: str, accepted: list[str]) -> bool:
    given = given.strip()
    if not given:
        return False
    if question_type in LETTER_TYPES:
        value = given.upper().strip(". ")
        if question_type in ("true_false_not_given", "yes_no_not_given"):
            value = SHORT.get(value.replace(" ", ""), value)
        return value in {a.upper() for a in accepted}
    return normalise(given) in {normalise(a) for a in accepted}


# ---------------------------------------------------------------- grammar
_CONTRACTIONS = {"n't": " not", "'re": " are", "'ve": " have", "'ll": " will", "'m": " am"}


def _loose(text: str) -> str:
    text = text.lower().replace("’", "'").replace("can't", "cannot").replace("won't", "will not").replace("can not", "cannot")
    for short, full in _CONTRACTIONS.items():
        text = text.replace(short, full)
    text = re.sub(r"\b(it|he|she|that|there|what|who)'s\b", r"\1 is", text)
    text = re.sub(r"[^\w\s']", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def _strict(text: str) -> str:
    return re.sub(r"\s+", " ", text.replace("’", "'").replace("“", '"').replace("”", '"')).strip()


def check_exercise(topic_slug: str, exercise_type: str, prompt: str, answers: list[str], given: str) -> bool:
    """Punctuation and capitals count only where they are the point of the exercise."""
    if exercise_type == "choice":
        return given.strip() in answers
    strict = topic_slug == "punctuation" or (exercise_type == "correction" and _loose(prompt) in {_loose(a) for a in answers})
    normal = _strict if strict else _loose
    return normal(given) in {normal(a) for a in answers}
